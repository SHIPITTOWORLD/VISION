# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
# Modified by VISION to extract redaction and retry statuses without the model SDK.
import json
import re
from dataclasses import asdict, is_dataclass
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, SecretStr

RETRYABLE_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})


def redact(value, secrets=()):
    """Remove configured secrets and opaque payloads, retaining useful chat text.

    Free-form task content remains sensitive: this is not general-purpose DLP.
    """
    if isinstance(value, SecretStr):
        return "[redacted]"
    if isinstance(value, bytes):
        return "[binary artifact omitted]"
    if is_dataclass(value):
        value = asdict(value)
    elif isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    if isinstance(value, dict):
        return {
            str(k): (
                "[redacted]"
                if any(
                    word in str(k).lower()
                    for word in (
                        "api_key",
                        "auth_token",
                        "password",
                        "authorization",
                        "signature",
                        "encrypted_content",
                    )
                )
                or str(k).lower()
                in {
                    "screenshot",
                    "history",
                    "provider_details",
                    "headers",
                    "token",
                    "cookie",
                    "set-cookie",
                }
                or str(k).lower().endswith("_token")
                else redact(v, secrets)
            )
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(v, secrets) for v in value]
    if isinstance(value, str):
        for secret in sorted(set(secrets), key=len, reverse=True):
            if secret:
                value = value.replace(secret, "[redacted]")
        if value.lstrip().startswith(("{", "[")):
            try:
                # Re-encode so the log keeps the value's original type.
                return json.dumps(redact(json.loads(value), secrets), ensure_ascii=False)
            except ValueError:
                pass

        def safe_url(match):
            try:
                parsed = urlsplit(match.group())
                return urlunsplit(
                    (parsed.scheme, parsed.netloc.rsplit("@", 1)[-1], parsed.path, "", "")
                )
            except ValueError:
                return "[URL omitted]"

        value = re.sub(r"https?://[^\s\"'<>]+", safe_url, value)
        value = re.sub(r"(?i)Bearer\s+[A-Za-z0-9._~+/-]+=*", "Bearer [redacted]", value)
        value = re.sub(r"data:image/[^\s\"']+", "[image omitted]", value)
        return value
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return "[" + type(value).__name__ + "]"
