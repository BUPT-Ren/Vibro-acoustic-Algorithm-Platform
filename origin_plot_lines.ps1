param([string]$Short = "稳压-3KPA")
$ErrorActionPreference = "Continue"
$d = "C:\Users\18324\Desktop\算法打包\算法打包\results\放散7_Origin数据\复现数据\$Short"
$out = "C:\Users\18324\Desktop\算法打包\算法打包\results\放散7_Origin数据\Origin复现\$Short"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$script:o = $null

function P([string]$csv, [string]$name, [string]$iy, [int]$xlog, [int]$ylog, [string]$xf, [string]$xt, [string]$yf, [string]$yt) {
    Get-Process Origin64 -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 800
    $script:o = New-Object -ComObject Origin.Application
    $script:o.Execute('new;')
    $script:o.Execute("impASC fname:=""$csv"";")
    $script:o.Execute("plotxy iy:=$iy plot:=200;")
    $xtype = if ($xlog -eq 1) { '2' } else { '0' }
    $ytype = if ($ylog -eq 1) { '2' } else { '0' }
    $script:o.Execute("layer.x.type=$xtype;")
    $script:o.Execute("layer.y.type=$ytype;")
    $script:o.Execute('layer -a;')
    if ($xf -ne '') { $script:o.Execute("layer.x.from=$xf;"); $script:o.Execute("layer.x.to=$xt;") }
    if ($yf -ne '') { $script:o.Execute("layer.y.from=$yf;"); $script:o.Execute("layer.y.to=$yt;") }
    $script:o.Execute('doc -uw;')
    $script:o.Execute('sec -p 0.4;')
    $script:o.Execute("expGraph type:=png path:=""$out"" filename:=""$name"" overwrite:=1;")
    Write-Output ("plotted " + $name)
}

P "$d\01_waveform.csv" "01_waveform" "(1,2)" 0 0 "" "" "" ""
P "$d\01_welch.csv" "01_welch_loglog" "(1,2)" 1 1 "10" "100000" "1e-14" "1e-6"
P "$d\01_envelope.csv" "01_envelope" "(1,2)" 0 1 "" "" "1" ""
P "$d\01_cepstrum.csv" "01_cepstrum" "(1,2)" 0 0 "" "" "" ""
P "$d\02_ewt.csv" "02_ewt" "((1,2),(1,3),(1,4),(1,5))" 0 0 "" "" "" ""
P "$d\03_emd.csv" "03_emd" "((1,2),(1,3),(1,4),(1,5),(1,6),(1,7))" 0 0 "" "" "" ""
P "$d\03_vmd.csv" "03_vmd" "((1,2),(1,3),(1,4),(1,5))" 0 0 "" "" "" ""
P "$d\03_ssa.csv" "03_ssa" "((1,2),(1,3))" 0 0 "" "" "" ""
P "$d\04_denoise_time.csv" "04_denoise_time" "((1,2),(1,3),(1,4),(1,5),(1,6),(1,7))" 0 0 "" "" "" ""
P "$d\04_denoise_psd.csv" "04_denoise_psd" "((1,2),(1,3),(1,4),(1,5),(1,6),(1,7))" 0 1 "" "" "" ""
P "$d\05_order.csv" "05_order" "(1,2)" 0 1 "" "" "" ""
P "$d\05_autocorr.csv" "05_autocorr" "(1,2)" 0 0 "" "" "" ""
P "$d\05_crosscorr.csv" "05_crosscorr" "(1,2)" 0 0 "" "" "" ""
P "$d\05_psd_peaks.csv" "05_psd" "(1,2)" 0 1 "" "" "" ""
P "$d\06_windows.csv" "06_windows" "((1,2),(1,3),(1,4))" 0 0 "" "" "" ""
P "$d\06_psd_compare.csv" "06_psd_compare" "(1,2)" 0 1 "" "" "" ""
P "$d\06_interp.csv" "06_interp" "((1,2),(1,3))" 0 0 "" "" "" ""
P "$d\06_filter.csv" "06_filter" "((1,2),(1,3),(1,4))" 0 0 "" "" "" ""
Write-Output "DONE"
