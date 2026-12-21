"""Koc mesajini Windows'un Turkce sesiyle (Microsoft Tolga) WAV'a cevirir; internet gerekmez.

Yalniz demo kaydi icin: tarayicinin kendi konusma sesi sekme kaydina girmez, sayfada calinan WAV girer.
Tek bir PowerShell sureci acik tutulur (acilisi ~1 sn, sonraki mesajlar ~0,1 sn); uretilenler bellekte saklanir.
"""
import base64
import subprocess
import threading

_BETIK = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media,ContentType=WindowsRuntime]
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media,ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and
  $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$s = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$ses = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -like 'tr*' } | Select-Object -First 1
if (-not $ses) { [Console]::Out.WriteLine('YOK'); exit }
$s.Voice = $ses
[Console]::Out.WriteLine('HAZIR')
while ($null -ne ($satir = [Console]::In.ReadLine())) {
  $metin = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($satir))
  $is = $asTask.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($s.SynthesizeTextToStreamAsync($metin)))
  $akis = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($is.Result)
  $bellek = New-Object IO.MemoryStream
  $akis.CopyTo($bellek)
  [Console]::Out.WriteLine([Convert]::ToBase64String($bellek.ToArray()))
}
"""

_kilit = threading.Lock()
_surec = None
_yok = False
_saklanan = {}


def _ac():
    global _surec, _yok
    if _yok or (_surec and _surec.poll() is None):
        return
    try:
        _surec = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
             base64.b64encode(_BETIK.encode("utf-16-le")).decode()],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="ascii",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _yok = _surec.stdout.readline().strip() != "HAZIR"
    except OSError:
        _yok = True


def seslendir(metin):
    """WAV bayt; bu bilgisayarda Turkce ses yoksa None."""
    with _kilit:
        if metin in _saklanan:
            return _saklanan[metin]
        _ac()
        if _yok:
            return None
        try:
            _surec.stdin.write(base64.b64encode(metin.encode("utf-8")).decode() + "\n")
            _surec.stdin.flush()
            wav = base64.b64decode(_surec.stdout.readline())
        except OSError:
            return None
        if wav:
            _saklanan[metin] = wav
        return wav or None
