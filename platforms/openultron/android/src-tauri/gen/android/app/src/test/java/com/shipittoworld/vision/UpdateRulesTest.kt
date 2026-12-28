package com.shipittoworld.vision

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateRulesTest {
    private val sha = "c49f7dd94f9f6034e79bed9a17df50cc023680cf841a0a92f2c79ed4ee771b2d"
    private val base = "https://github.com/SHIPITTOWORLD/VISION/releases/download"

    @Test fun onlyThisProjectsReleases() {
        assertTrue(UpdateRules.allowed("$base/v1.0.4-test/VISION-1.0.4-test-arm64.apk", sha))
        for (url in listOf(
            "http://github.com/SHIPITTOWORLD/VISION/releases/download/v1.0.4-test/a.apk",
            "https://github.com.evil.com/SHIPITTOWORLD/VISION/releases/download/v1/a.apk",
            "https://github.com/someone/OpenUltron/releases/download/v1/a.apk",
            "$base/other-v1.0.4/a.apk",
            "$base/v1/../../../../../someone/else/a.apk",
            "$base/v1/a.apk?x=/b.apk",
            "$base/v1/a.zip",
        )) assertFalse(url, UpdateRules.allowed(url, sha))
    }

    @Test fun neverWithoutAFingerprint() {
        assertFalse(UpdateRules.allowed("$base/v1.0.4-test/a.apk", ""))
        assertFalse(UpdateRules.allowed("$base/v1.0.4-test/a.apk", sha.drop(1)))
    }
}
