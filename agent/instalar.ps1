# Instala o agent do jarvisAnakin neste computador, no Windows.
#
#   .\instalar.ps1              instala e deixa rodando a cada boot
#   .\instalar.ps1 -Remover     desfaz tudo
#
# O agent acha o painel sozinho na rede; você só aprova o computador lá.
# Nada abre janela: ele roda em segundo plano, como um serviço.

param([switch]$Remover)

$ErrorActionPreference = 'Stop'
$pasta = $PSScriptRoot
$tarefa = 'jarvisAnakin agent'

function Diga($texto) { Write-Host "  $texto" }

if ($Remover) {
    Write-Host "`nRemovendo o agent..." -ForegroundColor Cyan
    try {
        if (Get-ScheduledTask -TaskName $tarefa -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $tarefa -Confirm:$false -ErrorAction Stop
            Diga "tarefa removida"
        }
    } catch { Diga "nao consegui remover a tarefa (sem permissao)" }
    $atalho = Join-Path ([Environment]::GetFolderPath('Startup')) 'jarvisAnakin agent.lnk'
    if (Test-Path $atalho) { Remove-Item $atalho -Force; Diga "atalho removido" }
    Get-Process python, pythonw -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and (Get-CimInstance Win32_Process -Filter "ProcessId=$($_.Id)").CommandLine -like '*agent.py*' } |
        ForEach-Object { Stop-Process -Id $_.Id -Force; Diga "processo $($_.Id) encerrado" }
    Write-Host "`nPronto. O config.json continua aqui, caso queira voltar.`n" -ForegroundColor Green
    exit 0
}

Write-Host "`nInstalando o agent do jarvisAnakin`n" -ForegroundColor Cyan

# ---------------------------------------------------------------- Python
$python = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $python) { $python = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $python) {
    Write-Host "Python nao encontrado." -ForegroundColor Red
    Write-Host "Instale em https://python.org/downloads (marque 'Add to PATH') e rode de novo.`n"
    exit 1
}
Diga "Python: $python"

# ---------------------------------------------------------------- psutil
# sem ele o agent funciona, mas sem memoria, rede nem processos
$temPsutil = $false
try {
    & (Get-Command python).Source -c "import psutil" 2>$null
    $temPsutil = ($LASTEXITCODE -eq 0)
} catch { }

if (-not $temPsutil) {
    Diga "instalando psutil (metricas completas)..."
    try {
        & (Get-Command python).Source -m pip install --quiet --disable-pip-version-check psutil 2>&1 | Out-Null
        Diga "psutil instalado"
    } catch {
        Diga "psutil falhou; o agent roda assim mesmo, com menos dados"
    }
} else {
    Diga "psutil ja estava instalado"
}

# -------------------------------------------------------- iniciar no login
# "pythonw" nao abre janela nenhuma. Tentamos a tarefa agendada (mais robusta,
# reinicia sozinha se cair); sem permissao de administrador, caímos no atalho
# na pasta Inicializar, que funciona para qualquer usuario.
$pythonw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $pythonw) { $pythonw = $python }

$agendou = $false
try {
    if (Get-ScheduledTask -TaskName $tarefa -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $tarefa -Confirm:$false -ErrorAction Stop
    }
    $acao = New-ScheduledTaskAction -Execute $pythonw `
        -Argument "`"$pasta\agent.py`"" -WorkingDirectory $pasta
    $gatilho = New-ScheduledTaskTrigger -AtLogOn
    $config = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $tarefa -Action $acao -Trigger $gatilho `
        -Settings $config -ErrorAction Stop `
        -Description 'Envia as metricas deste computador ao painel jarvisAnakin' | Out-Null
    Start-ScheduledTask -TaskName $tarefa
    Diga "tarefa criada: roda a cada login e se recupera sozinha"
    $agendou = $true
} catch {
    Diga "sem permissao para tarefa agendada; usando a pasta Inicializar"
}

if (-not $agendou) {
    $inicio = [Environment]::GetFolderPath('Startup')
    $atalho = Join-Path $inicio 'jarvisAnakin agent.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($atalho)
    $lnk.TargetPath = $pythonw
    $lnk.Arguments = "`"$pasta\agent.py`""
    $lnk.WorkingDirectory = $pasta
    $lnk.Description = 'Agent do painel jarvisAnakin'
    $lnk.Save()
    Diga "atalho criado em Inicializar: roda a cada login"
    Start-Process -FilePath $pythonw -ArgumentList "`"$pasta\agent.py`"" -WorkingDirectory $pasta
}
Diga "agent iniciado"

Write-Host "`nQuase la!" -ForegroundColor Green
Write-Host "  Abra o painel, va em Computadores e aprove este computador."
Write-Host "  Ele aparece na lista em alguns segundos.`n"
Write-Host "  Para desinstalar:  .\instalar.ps1 -Remover`n" -ForegroundColor DarkGray
