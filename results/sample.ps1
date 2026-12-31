param([int]$ServerId)
$server=Get-CimInstance Win32_Process -Filter "ParentProcessId=$ServerId" |Where-Object Name -eq 'python.exe'|Select-Object -First 1
if ($server) {$ServerId=$server.ProcessId}
while(Get-Process -Id $ServerId -ErrorAction SilentlyContinue) {
    $worker=Get-CimInstance Win32_Process -Filter "ParentProcessId=$ServerId" | Where-Object Name -in 'strata.exe','radiance-qwen4.exe'|Select-Object -First 1
    if ($worker) {
        $gpu=Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory | Where-Object Name -Like "pid_$($worker.ProcessId)_*"
        $mem=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
        [pscustomobject]@{time=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds();ws=[long]$worker.WorkingSetSize;freeMiB=$mem.AvailableMBytes;pageOut=$mem.PagesOutputPersec;dedicated=($gpu|Measure-Object DedicatedUsage -Sum).Sum;shared=($gpu|Measure-Object SharedUsage -Sum).Sum}|ConvertTo-Json -Compress
    }
    Start-Sleep -Seconds 1
}
