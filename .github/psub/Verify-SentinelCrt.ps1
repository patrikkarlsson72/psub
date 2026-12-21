#requires -Version 5.1
param(
    [Parameter(Mandatory)][string]$RequestPath,
    [string]$CrtDirectory,
    [string]$InstallerPath
)
$ErrorActionPreference = 'Stop'
$crt = (Get-Content -LiteralPath $RequestPath -Raw | ConvertFrom-Json).sentinel.crt

if ($CrtDirectory) {
    foreach ($entry in $crt.files.PSObject.Properties) {
        $path = Join-Path $CrtDirectory $entry.Name
        if ($crt.source -eq 'visual-studio' -and
            (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $entry.Value) {
            throw "Unexpected Visual Studio CRT SHA-256 for $($entry.Name)."
        }
        $signature = Get-AuthenticodeSignature -LiteralPath $path
        $version = [Diagnostics.FileVersionInfo]::GetVersionInfo($path)
        $fileVersion = '{0}.{1}.{2}.{3}' -f $version.FileMajorPart, $version.FileMinorPart, $version.FileBuildPart, $version.FilePrivatePart
        if ($signature.Status -ne 'Valid' -or
            $signature.SignerCertificate.Subject -notmatch '(?:^|,\s*)O=Microsoft Corporation(?:,|$)' -or
            $fileVersion -ne $crt.version) {
            throw "Unexpected publisher signature or version for $($entry.Name)."
        }
    }
} elseif ($InstallerPath) {
    $installer = New-Object -ComObject WindowsInstaller.Installer
    $database = $view = $record = $null
    try {
        $database = $installer.OpenDatabase($InstallerPath, 0)
        $view = $database.OpenView("SELECT ``File``, ``Version`` FROM ``File`` WHERE ``File`` = 'vcruntime140.dll' OR ``File`` = 'vcruntime140_1.dll'")
        $null = $view.Execute()
        $versions = @{}
        while ($record = $view.Fetch()) {
            try { $versions[$record.StringData(1)] = $record.StringData(2) }
            finally { $null = [Runtime.InteropServices.Marshal]::FinalReleaseComObject($record) }
        }
        foreach ($entry in $crt.files.PSObject.Properties) {
            if ($versions[$entry.Name] -ne $crt.version) {
                throw "Unexpected MSI file version for $($entry.Name)."
            }
        }
        $null = $view.Close()
    } finally {
        foreach ($object in $view, $database, $installer) {
            if ($null -ne $object) { $null = [Runtime.InteropServices.Marshal]::FinalReleaseComObject($object) }
        }
    }
} else {
    throw 'Provide a CRT input directory or an installer to verify.'
}
