# Derived from OpenUltron's ultron_brain._local_payload by Nitish. Apache-2.0.
# Modified for per-user model selection, optional images and non-streamed results.
def local_payload(model, instructions, prompt, screenshot):
    message = {"role": "user", "content": prompt}
    if screenshot:
        message["images"] = [screenshot.partition(",")[2]]
    return {
        "model": model,
        "messages": [{"role": "system", "content": instructions}, message],
        "stream": False,
        "think": False,
        "options": {"num_ctx": 16384, "num_predict": 2048},
    }
