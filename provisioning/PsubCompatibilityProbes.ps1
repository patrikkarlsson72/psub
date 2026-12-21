#requires -Version 5.1

function Invoke-CompatibilityProbe($Name, $Executable, [string[]]$Arguments, $Directory) {
    $output = Join-Path $Directory "$Name.log"
    # Native tools may write progress and warnings to stderr on Windows PowerShell.
    $ErrorActionPreference = 'Continue'
    $global:LASTEXITCODE = $null
    & $Executable @Arguments > $output 2>&1
    $code = $global:LASTEXITCODE
    if ($null -eq $code) { throw "Compatibility probe '$Name' did not return a native exit code." }
    return [ordered]@{ exitCode = $code; log = "$Name.log" }
}

function Invoke-PsubReleaseCompatibility {
    param($Python, $Tar, $Archive, $TestRoot, $Folder, $Result, [switch]$VerifyBootstrapVenv)

    $result.probes.extract = Invoke-CompatibilityProbe 'extract' $Tar @('-xf', $archive, '-C', $testRoot) $folder
    if ($result.probes.extract.exitCode -ne 0) { throw 'Source extraction failed.' }
    $source = Join-Path $testRoot "Python-$($result.target)"
    $result.probes.externalsHelper = Invoke-CompatibilityProbe 'externals-helper' $Python @(
        '-B', (Join-Path $source 'PCbuild\get_external.py'), '--help') $folder
    $result.probes.layoutHelper = Invoke-CompatibilityProbe 'layout-helper' $Python @(
        '-B', (Join-Path $source 'PC\layout\main.py'), '--help') $folder

    $venv = Join-Path $testRoot 'doc-venv'
    $result.probes.venv = Invoke-CompatibilityProbe 'venv' $Python @('-B', '-I', '-m', 'venv', $venv) $folder
    if ($result.probes.venv.exitCode -ne 0) { throw 'Documentation venv creation failed.' }
    $docPython = Join-Path $venv 'Scripts\python.exe'
    if ($VerifyBootstrapVenv) {
        $tls = @'
import ssl
import sys
import sysconfig
import urllib.request

assert not sysconfig.get_config_var("Py_GIL_DISABLED")
context = ssl.create_default_context()
assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
with urllib.request.urlopen(urllib.request.Request("https://www.python.org/", method="HEAD"),
                            context=context, timeout=20) as response:
    assert response.status == 200
print(sys.version)
print(ssl.OPENSSL_VERSION)
'@
        $tlsScript = Join-Path $testRoot 'bootstrap-tls.py'
        [IO.File]::WriteAllText($tlsScript, $tls)
        $result.probes.tls = Invoke-CompatibilityProbe 'tls' $docPython @('-I', '-B', $tlsScript) $folder
        $result.probes.venvPip = Invoke-CompatibilityProbe 'venv-pip' $docPython @('-I', '-m', 'pip', '--version') $folder
        if ($result.probes.tls.exitCode -ne 0 -or $result.probes.venvPip.exitCode -ne 0) {
            throw 'Bootstrap venv TLS or pip verification failed.'
        }
    }
    $requirements = Join-Path $source 'Doc\requirements.txt'
    $result.probes.requirements = Invoke-CompatibilityProbe 'requirements' $docPython @(
        '-I', '-m', 'pip', '--disable-pip-version-check', '--no-cache-dir', 'install', '-r', $requirements) $folder
    if ($result.probes.requirements.exitCode -ne 0) { throw 'Documentation requirements installation failed.' }
    $result.probes.compatSetuptools = Invoke-CompatibilityProbe 'setuptools' $docPython @(
        '-I', '-m', 'pip', '--disable-pip-version-check', '--no-cache-dir', 'install', 'setuptools<81') $folder
    $result.probes.pkgResources = Invoke-CompatibilityProbe 'pkg-resources' $docPython @(
        '-I', '-c', 'import pkg_resources') $folder
    $result.probes.pipCheck = Invoke-CompatibilityProbe 'pip-check' $docPython @('-I', '-m', 'pip', 'check') $folder
    $result.probes.freeze = Invoke-CompatibilityProbe 'pip-freeze' $docPython @('-I', '-m', 'pip', 'freeze') $folder
    $result.probes.sphinxVersion = Invoke-CompatibilityProbe 'sphinx-version' $docPython @('-I', '-m', 'sphinx', '--version') $folder
    $result.probes.documentation = Invoke-CompatibilityProbe 'documentation' $docPython @(
        '-I', '-m', 'sphinx', '-b', 'dummy', '-j', '2', (Join-Path $source 'Doc'), (Join-Path $testRoot 'docs')) $folder
    if (@($result.probes.Values | Where-Object { $_.exitCode -ne 0 }).Count -gt 0) {
        throw 'One or more compatibility probes failed.'
    }
}
