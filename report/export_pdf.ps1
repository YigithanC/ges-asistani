# report/rapor.docx -> report/rapor.pdf (Microsoft Word COM otomasyonu).
# Kullanım: powershell -ExecutionPolicy Bypass -File report/export_pdf.ps1
# Not: ExportAsFixedFormat bu bilgisayarda takıldığı için SaveAs2 + wdFormatPDF (17) kullanılır.
# Word bazen proje klasöründeki mevcut PDF'in üzerine yazmadan başarı bildirdiği için
# PDF önce %TEMP%'e yazılır, sonra kopyalanır.
$ErrorActionPreference = 'Stop'
[string]$docx = (Join-Path $PSScriptRoot 'rapor.docx')
[string]$pdf = (Join-Path $PSScriptRoot 'rapor.pdf')
[string]$tmp = (Join-Path $env:TEMP 'ges_rapor_export.pdf')
$format = 17   # wdFormatPDF
if (Test-Path $tmp) { Remove-Item $tmp }
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $d = $word.Documents.Open($docx, $false, $true, $false)
    $d.SaveAs2([ref]$tmp, [ref]$format)
    "sayfa: " + $d.ComputeStatistics(2)
    $d.Close([ref]0)
} finally {
    $word.Quit()
}
Copy-Item $tmp $pdf -Force
"kaydedildi: $pdf"
