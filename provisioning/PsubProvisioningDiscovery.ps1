#requires -Version 5.1

function Get-PsubProvisioningDiscoveryScript {
    param([string]$BuildScript)

    $tokens = $null
    $parseErrors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($BuildScript, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors) { throw 'The existing PSUB CLI could not be parsed.' }

    # Include the CLI's native command runner and its logging dependencies.
    # Only import top-level function definitions, never the build entry point.
    $names = @('Get-VsWherePath', 'Get-InstalledWindowsSdkVersions', 'Resolve-WindowsSdkVersion',
        'Get-VisualStudioInstallations', 'Find-VisualStudioInstallation', 'Import-VisualStudioEnvironment',
        'Invoke-Cmd', 'Write-Log', 'Write-Info', 'Write-Err')
    $definitions = foreach ($name in $names) {
        $matching = @($ast.EndBlock.Statements | Where-Object {
            $_ -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $_.Name -eq $name
        })
        if ($matching.Count -ne 1) {
            throw "Expected one top-level PSUB discovery helper named '$name'; found $($matching.Count)."
        }
        $matching[0].Extent.Text
    }
    return [scriptblock]::Create(($definitions -join [Environment]::NewLine))
}

function Test-PsubProvisioningBootstrap {
    param([string]$Path, [string]$ExpectedVersion)

    $bootstrap = Get-PsubBootstrapPython -Path $Path
    if ($bootstrap.Number -ne [version]$ExpectedVersion -or $bootstrap.Architecture -ne 'x64' -or
        -not $bootstrap.NativeWindows -or -not $bootstrap.Final) {
        throw 'Bootstrap Python did not report the pinned final Windows x64 CPython version.'
    }
}
