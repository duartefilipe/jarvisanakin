# Instala o server do jarvisAnakin neste computador, no Windows.
#
#   .\instalar.ps1              instala e deixa rodando a cada boot
#   .\instalar.ps1 -Remover     desfaz tudo
#
# Use isto quando o server roda num PC Windows. No servidor da casa, prefira o
# Docker: lá o `restart: unless-stopped` do compose já cuida disso.
#
# Nada abre janela: o server fica em segundo plano e o painel continua em
# http://localhost:8780.

param([switch]$Remover)

$ErrorActionPreference = 'Stop'
$pasta = $PSScriptRoot
$tarefa = 'jarvisAnakin server'
$atalho = Join-Path ([Environment]::GetFolderPath('Startup')) 'jarvisAnakin server.lnk'

function Diga($texto) { Write-Host "  $texto" }

if ($Remover) {
    Write-Host "`nRemovendo o server..." -ForegroundColor Cyan
    try {
        if (Get-ScheduledTask -TaskName $tarefa -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $tarefa -Confirm:$false -ErrorAction Stop
            Diga "tarefa removida"
        }
    } catch { Diga "nao consegui remover a tarefa (sem permissao)" }
    if (Test-Path $atalho) { Remove-Item $atalho -Force; Diga "atalho removido" }
    Get-Process python, pythonw -ErrorAction SilentlyContinue | ForEach-Object {
        $cmd = (Get-CimInstance Win32_Process -Filter "ProcessId=$($_.Id)" -ErrorAction SilentlyContinue).CommandLine
        if ($cmd -like '*server.py*') { Stop-Process -Id $_.Id -Force; Diga "processo $($_.Id) encerrado" }
    }
    Write-Host "`nPronto. Os dados em data\ continuam aqui.`n" -ForegroundColor Green
    exit 0
}

Write-Host "`nInstalando o server do jarvisAnakin`n" -ForegroundColor Cyan

$python = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $python) { $python = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $python) {
    Write-Host "Python nao encontrado." -ForegroundColor Red
    Write-Host "Instale em https://python.org/downloads (marque 'Add to PATH') e rode de novo.`n"
    exit 1
}
Diga "Python: $python"

# ------------------------------------------------------ iniciar no login
# A tarefa agendada é melhor (reinicia sozinha se cair), mas exige permissão de
# administrador. Sem ela, o atalho na pasta Inicializar resolve.
$agendou = $false
try {
    if (Get-ScheduledTask -TaskName $tarefa -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $tarefa -Confirm:$false -ErrorAction Stop
    }
    $acao = New-ScheduledTaskAction -Execute $python `
        -Argument "`"$pasta\server.py`"" -WorkingDirectory $pasta
    $gatilho = New-ScheduledTaskTrigger -AtLogOn
    $config = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $tarefa -Action $acao -Trigger $gatilho `
        -Settings $config -ErrorAction Stop `
        -Description 'Painel jarvisAnakin: serve a tela e recebe os agents' | Out-Null
    Start-ScheduledTask -TaskName $tarefa
    Diga "tarefa criada: roda a cada login e se recupera sozinha"
    $agendou = $true
} catch {
    Diga "sem permissao para tarefa agendada; usando a pasta Inicializar"
}

if (-not $agendou) {
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($atalho)
    $lnk.TargetPath = $python
    $lnk.Arguments = "`"$pasta\server.py`""
    $lnk.WorkingDirectory = $pasta
    $lnk.Description = 'Painel jarvisAnakin'
    $lnk.Save()
    Diga "atalho criado em Inicializar: roda a cada login"
    Start-Process -FilePath $python -ArgumentList "`"$pasta\server.py`"" -WorkingDirectory $pasta
}

# espera o server responder antes de dizer que está pronto
$ok = $false
foreach ($i in 1..15) {
    Start-Sleep -Seconds 1
    try {
        if ((Invoke-RestMethod 'http://127.0.0.1:8780/api/health' -TimeoutSec 2).ok) { $ok = $true; break }
    } catch { }
}

if ($ok) {
    Diga "server no ar"
    Write-Host "`nPronto!" -ForegroundColor Green
    Write-Host "  Abra o painel em http://localhost:8780"
    # o endereço que os outros aparelhos usam: o da rota de saída, não o do
    # WSL nem o de uma rede virtual do Docker
    $ip = $null
    try {
        $rota = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
            Sort-Object RouteMetric | Select-Object -First 1
        $ip = (Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $rota.InterfaceIndex |
            Where-Object { $_.IPAddress -notlike '127.*' } | Select-Object -First 1).IPAddress
    } catch { }
    if ($ip) { Write-Host "  Dos outros aparelhos: http://${ip}:8780" }
    Write-Host ""
} else {
    Write-Host "`nO server nao respondeu a tempo." -ForegroundColor Yellow
    Write-Host "  Rode '$python `"$pasta\server.py`"' a mao para ver a mensagem de erro.`n"
}
Write-Host "  Para desinstalar:  .\instalar.ps1 -Remover`n" -ForegroundColor DarkGray
