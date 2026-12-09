param([string]$Path, [string]$SpecPath)
$ErrorActionPreference = "Stop"
$spec = Get-Content -LiteralPath $SpecPath -Raw | ConvertFrom-Json
$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false
try {
    $wb = $excel.Workbooks.Open($Path, 0, $true)
    $excel.CalculateFull()
    $result = @{}
    foreach ($item in $spec) {
        $ws = $wb.Worksheets.Item($item.sheet)
        $result[$item.key] = $ws.Range($item.cell).Value2
    }
    $result | ConvertTo-Json -Compress
    $wb.Close($false)
} finally {
    $excel.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null
}
