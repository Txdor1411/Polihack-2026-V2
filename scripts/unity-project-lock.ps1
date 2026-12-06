function Test-UnityProjectOpen {
    [CmdletBinding()]
    param([Parameter(Mandatory)][string]$ProjectPath)

    $lockPath = Join-Path $ProjectPath 'Temp\UnityLockfile'
    if (!(Test-Path -LiteralPath $lockPath -PathType Leaf)) { return $false }
    $lockStream = $null
    try {
        # A stale file alone does not mean Unity is open. Check its actual OS lock.
        $lockStream = [IO.File]::Open($lockPath, [IO.FileMode]::Open,
            [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
        return $false
    } catch [IO.FileNotFoundException] {
        return $false # The Editor may have closed between the existence check and open.
    } catch [IO.IOException] {
        # Windows sharing/lock violation only; surface other I/O failures normally.
        $nativeCode = $_.Exception.HResult -band 0xffff
        if ($nativeCode -eq 32 -or $nativeCode -eq 33) { return $true }
        throw
    } finally {
        if ($null -ne $lockStream) { $lockStream.Dispose() }
    }
}
