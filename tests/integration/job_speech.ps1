$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$fmt=[System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile((Join-Path $pwd "spoken-job.wav"),$fmt)
$s.Speak("Hey Vision apply to this job in August Chrome")
$s.SetOutputToNull()
$s.SetOutputToWaveFile((Join-Path $pwd "continue.wav"),$fmt)
$s.Speak("Hey Vision continue")
$s.Dispose()
