# Ajudante do agent no Windows: le midia, volume e bateria, e executa comandos.
# Fica rodando e atende uma linha de pedido por vez, respondendo uma linha de
# JSON. Assim o agent nao paga o custo de abrir um PowerShell a cada ciclo.
#
# Pedidos aceitos (uma palavra por linha, argumentos separados por espaco):
#   snapshot                 -> {"media":{...},"audio":{...},"battery":{...}}
#   media <acao>             -> playpause | play | pause | next | prev | stop
#   volume set <0-100>       -> ajusta o volume principal
#   volume mute|unmute|toggle
#   gpu                      -> {"gpus":[{name,percent,vramUsedMb,vramTotalMb,integrada}]}
#   tela desligar            -> apaga o monitor
#   icone <caminho do exe>   -> {"png":"data:image/png;base64,..."} 32 px
#   foto <caminho>           -> {"dados":"<jpeg em base64>"} com 1600 px no lado maior
#   quit

$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
# sem UTF-8 nas duas pontas, acento de titulo de musica chega quebrado no painel
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
[Console]::InputEncoding = $utf8
$OutputEncoding = $utf8

Add-Type -AssemblyName System.Runtime.WindowsRuntime

$script:AsTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Await($op, $type) {
  if (-not $script:AsTask) { return $null }
  $t = $script:AsTask.MakeGenericMethod($type).Invoke($null, @($op))
  if (-not $t.Wait(4000)) { return $null }
  return $t.Result
}

$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media, ContentType = WindowsRuntime]

function Get-Session {
  $mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
  if (-not $mgr) { return $null }
  return $mgr.GetCurrentSession()
}

# A capa vem como stream do WinRT. O PowerShell 5.1 não projeta
# IRandomAccessStream nem compila contra .winmd, então chegamos a um Stream do
# .NET pela extensão AsStreamForRead, achada por reflexão.
$script:TipoStream = [Type]::GetType('Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows, ContentType=WindowsRuntime')
$script:AsStream = [System.IO.WindowsRuntimeStreamExtensions].GetMethods() |
  Where-Object { $_.Name -eq 'AsStreamForRead' -and $_.GetParameters().Count -eq 1 } |
  Select-Object -First 1

# A mesma capa não é relida a cada ciclo: a chave é a faixa. Só o acerto fica
# guardado. O navegador (YouTube, Netflix) publica o título antes da imagem,
# então uma falha é tentada de novo alguns segundos depois, em vez de deixar a
# faixa sem capa até ela acabar.
$script:CapaChave = ''
$script:CapaDados = $null
$script:CapaFalhaChave = ''
$script:CapaFalhaEm = [datetime]::MinValue
$script:CapaTentativas = 0

Add-Type -AssemblyName System.Drawing

# capa gigante (o navegador manda a miniatura do vídeo em alta) não cabe no
# relatório: em vez de descartar, reduz para 512 px em JPEG
function Reduzir-Capa([byte[]]$bytes) {
  $entrada = New-Object System.IO.MemoryStream(,$bytes)
  $img = [System.Drawing.Image]::FromStream($entrada)
  try {
    $fator = [math]::Min(1.0, 512.0 / [math]::Max($img.Width, $img.Height))
    $w = [math]::Max(1, [int]($img.Width * $fator))
    $h = [math]::Max(1, [int]($img.Height * $fator))
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.DrawImage($img, 0, 0, $w, $h)
    $g.Dispose()
    $saida = New-Object System.IO.MemoryStream
    $bmp.Save($saida, [System.Drawing.Imaging.ImageFormat]::Jpeg)
    $bmp.Dispose()
    return $saida.ToArray()
  } finally {
    $img.Dispose()
    $entrada.Dispose()
  }
}

function Get-Capa($props, $chave) {
  if ($chave -eq $script:CapaChave) { return $script:CapaDados }
  if ($chave -eq $script:CapaFalhaChave) {
    # quem não tem capa nenhuma (Netflix no app) para de ser perguntado
    if ($script:CapaTentativas -ge 10) { return $null }
    if (((Get-Date) - $script:CapaFalhaEm).TotalSeconds -lt 3) { return $null }
  } else {
    $script:CapaFalhaChave = $chave
    $script:CapaTentativas = 0
  }
  $script:CapaFalhaEm = Get-Date
  $script:CapaTentativas++
  if (-not $props.Thumbnail -or -not $script:TipoStream -or -not $script:AsStream) {
    return $null
  }
  try {
    $stream = Await ($props.Thumbnail.OpenReadAsync()) $script:TipoStream
    if (-not $stream) { return $null }
    $net = $script:AsStream.Invoke($null, @($stream))
    $ms = New-Object System.IO.MemoryStream
    $net.CopyTo($ms)
    $bytes = $ms.ToArray()
    $ms.Dispose()
    if ($bytes.Length -eq 0) { return $null }
    if ($bytes.Length -gt 300000) { $bytes = Reduzir-Capa $bytes }
    if ($bytes.Length -eq 0 -or $bytes.Length -gt 400000) { return $null }
    $tipo = if ($bytes[0] -eq 0xFF -and $bytes[1] -eq 0xD8) { 'jpeg' } else { 'png' }
    $script:CapaChave = $chave
    $script:CapaDados = "data:image/$tipo;base64," + [Convert]::ToBase64String($bytes)
    return $script:CapaDados
  } catch {
    return $null
  }
}

$audioSource = @"
using System;
using System.Runtime.InteropServices;
// A ordem dos metodos E a vtable do COM: um slot fora de lugar faz o Windows
// pular para o endereco errado e derrubar o processo. Esta e a ordem oficial
// de IAudioEndpointVolume (endpointvolume.h), com os nomes que nao usamos
// preenchidos na posicao certa.
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAudioEndpointVolume {
  int RegisterControlChangeNotify(IntPtr pNotify);
  int UnregisterControlChangeNotify(IntPtr pNotify);
  int GetChannelCount(out uint count);
  int SetMasterVolumeLevel(float level, ref Guid ctx);
  int SetMasterVolumeLevelScalar(float level, ref Guid ctx);
  int GetMasterVolumeLevel(out float level);
  int GetMasterVolumeLevelScalar(out float level);
  int SetChannelVolumeLevel(uint ch, float level, ref Guid ctx);
  int SetChannelVolumeLevelScalar(uint ch, float level, ref Guid ctx);
  int GetChannelVolumeLevel(uint ch, out float level);
  int GetChannelVolumeLevelScalar(uint ch, out float level);
  int SetMute([MarshalAs(UnmanagedType.Bool)] bool mute, ref Guid ctx);
  int GetMute([MarshalAs(UnmanagedType.Bool)] out bool mute);
  int GetVolumeStepInfo(out uint step, out uint count);
  int VolumeStepUp(ref Guid ctx);
  int VolumeStepDown(ref Guid ctx);
  int QueryHardwareSupport(out uint mask);
  int GetVolumeRange(out float min, out float max, out float inc);
}
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDevice {
  int Activate(ref Guid id, int ctx, IntPtr p,
               [MarshalAs(UnmanagedType.IUnknown)] out object o);
}
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceEnumerator {
  int EnumAudioEndpoints(int flow, int mask, out IntPtr devices);
  int GetDefaultAudioEndpoint(int flow, int role, out IMMDevice dev);
}
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDeviceEnumeratorComObject { }
public class JarvisAudio {
  static IAudioEndpointVolume Endpoint() {
    var e = (IMMDeviceEnumerator)new MMDeviceEnumeratorComObject();
    IMMDevice d;
    // 0 = saida (eRender), 1 = multimidia (eMultimedia)
    int hr = e.GetDefaultAudioEndpoint(0, 1, out d);
    if (hr != 0 || d == null) throw new Exception("sem dispositivo de saida");
    var g = typeof(IAudioEndpointVolume).GUID;
    object o;
    hr = d.Activate(ref g, 23, IntPtr.Zero, out o);   // 23 = CLSCTX_ALL
    if (hr != 0 || o == null) throw new Exception("sem controle de volume");
    return (IAudioEndpointVolume)o;
  }
  public static float Get() { float l; Endpoint().GetMasterVolumeLevelScalar(out l); return l; }
  public static bool Muted() { bool m; Endpoint().GetMute(out m); return m; }
  public static void Set(float level) { var g = Guid.Empty; Endpoint().SetMasterVolumeLevelScalar(level, ref g); }
  public static void Mute(bool on) { var g = Guid.Empty; Endpoint().SetMute(on, ref g); }
}
"@
Add-Type -TypeDefinition $audioSource

function Get-Snapshot {
  $out = [ordered]@{}
  $s = Get-Session
  if ($s) {
    $p = Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
    $i = $s.GetPlaybackInfo()
    if ($p -and $p.Title) {
      $app = ([string]$s.SourceAppUserModelId) -replace '\.exe$', ''
      $media = [ordered]@{
        playing = ($i.PlaybackStatus -eq 'Playing')
        title   = [string]$p.Title
        artist  = [string]$p.Artist
        album   = [string]$p.AlbumTitle
        app     = $app
      }
      # onde está e quanto falta: é o que desenha a barra de progresso
      try {
        $tl = $s.GetTimelineProperties()
        if ($tl -and $tl.EndTime.TotalSeconds -gt 0) {
          $media.position = [int]$tl.Position.TotalSeconds
          $media.duration = [int]$tl.EndTime.TotalSeconds
        }
      } catch { }
      # quais botões fazem sentido mostrar
      try {
        $c = $i.Controls
        $media.canNext = [bool]$c.IsNextEnabled
        $media.canPrev = [bool]$c.IsPreviousEnabled
      } catch { }
      $capa = Get-Capa $p "$($p.Title)|$($p.Artist)|$app"
      if ($capa) { $media.art = $capa }
      $out.media = $media
    }
  }
  try {
    $out.audio = [ordered]@{
      volume = [int][math]::Round([JarvisAudio]::Get() * 100)
      max    = 100
      muted  = [bool][JarvisAudio]::Muted()
    }
  } catch { }
  try {
    $b = Get-CimInstance Win32_Battery -ErrorAction Stop | Select-Object -First 1
    if ($b -and $null -ne $b.EstimatedChargeRemaining) {
      $out.battery = [ordered]@{
        percent  = [int]$b.EstimatedChargeRemaining
        full     = 100
        charging = ($b.BatteryStatus -eq 2)
      }
    }
  } catch { }
  return $out
}

$script:MetodosMidia = @{
  'playpause' = 'TryTogglePlayPauseAsync'
  'play'      = 'TryPlayAsync'
  'pause'     = 'TryPauseAsync'
  'next'      = 'TrySkipNextAsync'
  'prev'      = 'TrySkipPreviousAsync'
  'stop'      = 'TryStopAsync'
}

function Invoke-Media($acao) {
  $metodo = $script:MetodosMidia[$acao]
  if (-not $metodo) { return @{ ok = $false; error = "acao desconhecida: $acao" } }
  $s = Get-Session
  if (-not $s) { return @{ ok = $false; error = 'nenhum aplicativo tocando' } }
  $null = Await ($s.$metodo()) ([bool])
  return @{ ok = $true }
}

function Invoke-Volume($acao, $valor) {
  try {
    # if/else em vez de switch: um 'break' de switch aqui sairia do laco
    # principal e mataria o ajudante inteiro
    if ($acao -eq 'set') {
      $n = [int]$valor
      if ($n -lt 0) { $n = 0 }
      if ($n -gt 100) { $n = 100 }
      [JarvisAudio]::Set($n / 100.0)
    }
    elseif ($acao -eq 'mute')   { [JarvisAudio]::Mute($true) }
    elseif ($acao -eq 'unmute') { [JarvisAudio]::Mute($false) }
    elseif ($acao -eq 'toggle') {
      $estava = [JarvisAudio]::Muted()
      [JarvisAudio]::Mute(-not $estava)
    }
    else { return @{ ok = $false; error = "acao desconhecida: $acao" } }
    return @{ ok = $true }
  } catch {
    return @{ ok = $false; error = $_.Exception.Message }
  }
}

# ------------------------------------------------------------------ GPU
# Qualquer placa (AMD, Intel, NVIDIA): o uso vem dos contadores "GPU Engine" do
# Windows, os mesmos do Gerenciador de Tarefas, e o nome e a memoria de cada
# placa vêm do DXGI. O LUID liga uma coisa à outra.
$gpuSource = @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
[StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
public struct JarvisAdapterDesc {
  [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string Description;
  public uint VendorId, DeviceId, SubSysId, Revision;
  public UIntPtr DedicatedVideoMemory, DedicatedSystemMemory, SharedSystemMemory;
  public uint LuidLow; public int LuidHigh; public uint Flags;
}
// A ordem dos metodos E a vtable: IDXGIObject (4), IDXGIAdapter (3), IDXGIAdapter1 (1)
[Guid("29038f61-3839-4626-91fd-086879011a05"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IJarvisAdapter1 {
  void SetPrivateData(); void SetPrivateDataInterface(); void GetPrivateData(); void GetParent();
  void EnumOutputs(); void GetDesc(); void CheckInterfaceSupport();
  [PreserveSig] int GetDesc1(out JarvisAdapterDesc desc);
}
// IDXGIObject (4), IDXGIFactory (5), IDXGIFactory1 (2)
[Guid("770aae78-f26f-4dba-a829-253c83d1b387"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IJarvisFactory1 {
  void SetPrivateData(); void SetPrivateDataInterface(); void GetPrivateData(); void GetParent();
  void EnumAdapters(); void MakeWindowAssociation(); void GetWindowAssociation();
  void CreateSwapChain(); void CreateSoftwareAdapter();
  [PreserveSig] int EnumAdapters1(uint i, out IJarvisAdapter1 a);
  [PreserveSig] bool IsCurrent();
}
public class JarvisGpu {
  [DllImport("dxgi.dll")] static extern int CreateDXGIFactory1(ref Guid riid,
    [MarshalAs(UnmanagedType.Interface)] out IJarvisFactory1 f);
  public static List<object[]> Placas() {
    var lista = new List<object[]>();
    var g = typeof(IJarvisFactory1).GUID;
    IJarvisFactory1 f;
    if (CreateDXGIFactory1(ref g, out f) != 0 || f == null) return lista;
    for (uint i = 0; i < 16; i++) {
      IJarvisAdapter1 a;
      if (f.EnumAdapters1(i, out a) != 0 || a == null) break;
      JarvisAdapterDesc d;
      if (a.GetDesc1(out d) == 0 && (d.Flags & 2) == 0) {   // 2 = adaptador de software
        string luid = String.Format("luid_0x{0:X8}_0x{1:X8}", d.LuidHigh, d.LuidLow);
        lista.Add(new object[] { d.Description, luid,
          (double)d.DedicatedVideoMemory.ToUInt64(), (double)d.SharedSystemMemory.ToUInt64() });
      }
    }
    return lista;
  }
}
"@
try { Add-Type -TypeDefinition $gpuSource } catch { }

$script:Placas = $null
$script:GpuCont = @{}
$script:GpuMem = @{}
$script:GpuRenovado = [datetime]::MinValue

function Get-Gpus {
  if ($null -eq $script:Placas) {
    $script:Placas = @()
    try { foreach ($p in [JarvisGpu]::Placas()) { $script:Placas += ,$p } } catch { }
    # o mesmo adaptador aparece uma vez por saida em alguns drivers
    $vistos = @{}
    $script:Placas = @($script:Placas | Where-Object {
      if ($vistos.ContainsKey($_[1])) { $false } else { $vistos[$_[1]] = 1; $true } })
  }
  if ($script:Placas.Count -eq 0) { return $null }
  # processos abrem e fecham: a lista de contadores é refeita de tempos em tempos
  if (((Get-Date) - $script:GpuRenovado).TotalSeconds -gt 20) {
    $script:GpuRenovado = Get-Date
    $novo = @{}
    try {
      $cat = New-Object System.Diagnostics.PerformanceCounterCategory('GPU Engine')
      foreach ($n in $cat.GetInstanceNames()) {
        if ($n -notmatch 'engtype_3D') { continue }
        if ($script:GpuCont.ContainsKey($n)) { $novo[$n] = $script:GpuCont[$n]; continue }
        try {
          $c = New-Object System.Diagnostics.PerformanceCounter('GPU Engine', 'Utilization Percentage', $n, $true)
          $null = $c.NextValue()
          $novo[$n] = $c
        } catch { }
      }
    } catch { }
    foreach ($k in $script:GpuCont.Keys) { if (-not $novo.ContainsKey($k)) { $script:GpuCont[$k].Dispose() } }
    $script:GpuCont = $novo
    $script:GpuMem = @{}
    try {
      $cat = New-Object System.Diagnostics.PerformanceCounterCategory('GPU Adapter Memory')
      foreach ($n in $cat.GetInstanceNames()) {
        if ($n -match '(luid_0x[0-9A-Fa-f]+_0x[0-9A-Fa-f]+)') {
          $script:GpuMem[$matches[1].ToLower()] = @(
            (New-Object System.Diagnostics.PerformanceCounter('GPU Adapter Memory', 'Dedicated Usage', $n, $true)),
            (New-Object System.Diagnostics.PerformanceCounter('GPU Adapter Memory', 'Shared Usage', $n, $true)))
        }
      }
    } catch { }
  }
  $uso = @{}
  foreach ($kv in $script:GpuCont.GetEnumerator()) {
    if ($kv.Key -match '(luid_0x[0-9A-Fa-f]+_0x[0-9A-Fa-f]+)') {
      $l = $matches[1].ToLower()
      try { $uso[$l] = [double]$uso[$l] + $kv.Value.NextValue() } catch { }
    }
  }
  $lista = @()
  foreach ($p in $script:Placas) {
    $l = $p[1].ToLower()
    $mem = $script:GpuMem[$l]
    $usadaDed = 0; $usadaComp = 0
    if ($mem) { try { $usadaDed = $mem[0].NextValue(); $usadaComp = $mem[1].NextValue() } catch { } }
    $dedicada = [double]$p[2]
    # placa integrada não tem memória própria: usa a compartilhada
    $integrada = $dedicada -lt 600MB
    $lista += [ordered]@{
      name        = [string]$p[0]
      percent     = [math]::Round([math]::Min(100, [double]$uso[$l]), 1)
      vramUsedMb  = [math]::Round(($(if ($integrada) { $usadaComp } else { $usadaDed })) / 1MB)
      vramTotalMb = [math]::Round(($(if ($integrada) { [double]$p[3] } else { $dedicada })) / 1MB)
      integrada   = $integrada
    }
  }
  return $lista
}

# --------------------------------------------------------- ícones e fotos
$script:IconeCache = @{}
function Get-Icone($caminho) {
  if ($script:IconeCache.ContainsKey($caminho)) { return $script:IconeCache[$caminho] }
  $r = @{ ok = $false }
  try {
    $ic = [System.Drawing.Icon]::ExtractAssociatedIcon($caminho)
    if ($ic) {
      $bmp = New-Object System.Drawing.Bitmap 32, 32
      $g = [System.Drawing.Graphics]::FromImage($bmp)
      $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
      $g.DrawIcon($ic, (New-Object System.Drawing.Rectangle 0, 0, 32, 32))
      $g.Dispose()
      $ms = New-Object System.IO.MemoryStream
      $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
      $bmp.Dispose(); $ic.Dispose()
      $r = @{ ok = $true; png = 'data:image/png;base64,' + [Convert]::ToBase64String($ms.ToArray()) }
    }
  } catch { }
  $script:IconeCache[$caminho] = $r
  return $r
}

# A foto vai reduzida para o server: o original do celular tem 4 a 12 MB e a
# tela do painel não mostra mais que isto. A orientação do EXIF é aplicada
# aqui, senão a foto tirada em pé aparece deitada.
function Get-FotoReduzida($caminho, $lado) {
  try {
    $img = [System.Drawing.Image]::FromFile($caminho)
  } catch { return @{ ok = $false; error = 'nao consegui abrir a foto' } }
  try {
    if ($img.PropertyIdList -contains 0x0112) {
      $o = [int]$img.GetPropertyItem(0x0112).Value[0]
      $giro = @{ 3 = 'Rotate180FlipNone'; 6 = 'Rotate90FlipNone'; 8 = 'Rotate270FlipNone';
                 2 = 'RotateNoneFlipX'; 4 = 'Rotate180FlipX'; 5 = 'Rotate90FlipX'; 7 = 'Rotate270FlipX' }[$o]
      if ($giro) { $img.RotateFlip([System.Drawing.RotateFlipType]$giro) }
    }
    $fator = [math]::Min(1.0, [double]$lado / [math]::Max($img.Width, $img.Height))
    $w = [math]::Max(1, [int]($img.Width * $fator)); $h = [math]::Max(1, [int]($img.Height * $fator))
    $bmp = New-Object System.Drawing.Bitmap $w, $h
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.DrawImage($img, 0, 0, $w, $h)
    $g.Dispose()
    $codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
    $par = New-Object System.Drawing.Imaging.EncoderParameters 1
    $par.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), ([long]80)
    $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, $codec, $par)
    $bmp.Dispose()
    return @{ ok = $true; dados = [Convert]::ToBase64String($ms.ToArray()) }
  } catch {
    return @{ ok = $false; error = $_.Exception.Message }
  } finally {
    $img.Dispose()
  }
}

# ------------------------------------------------------------- tela
Add-Type -Namespace JarvisTela -Name Win -MemberDefinition @"
[DllImport("user32.dll")] public static extern IntPtr PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
"@
function Invoke-Tela($acao) {
  if ($acao -eq 'desligar') {
    # 0xFFFF = todas as janelas, 0x0112 = WM_SYSCOMMAND, 0xF170 = SC_MONITORPOWER, 2 = desligar
    $null = [JarvisTela.Win]::PostMessage([IntPtr]0xFFFF, 0x0112, [IntPtr]0xF170, [IntPtr]2)
    return @{ ok = $true }
  }
  return @{ ok = $false; error = "acao desconhecida: $acao" }
}

# pronto para receber pedidos
Write-Output '{"ready":true}'

while ($true) {
  $linha = [Console]::In.ReadLine()
  if ($null -eq $linha) { break }
  $linha = $linha.Trim()
  if (-not $linha) { continue }
  $partes = $linha -split '\s+'
  if ($partes[0] -eq 'quit') { break }
  # if/else, não switch: um 'break' dentro de switch escaparia deste laço
  if ($partes[0] -eq 'snapshot')  { $resposta = Get-Snapshot }
  elseif ($partes[0] -eq 'media')  { $resposta = Invoke-Media $partes[1] }
  elseif ($partes[0] -eq 'volume') { $resposta = Invoke-Volume $partes[1] $partes[2] }
  elseif ($partes[0] -eq 'gpu')    { $resposta = @{ ok = $true; gpus = @(Get-Gpus) } }
  elseif ($partes[0] -eq 'tela')   { $resposta = Invoke-Tela $partes[1] }
  # caminhos têm espaço: o argumento é o resto da linha, não a segunda palavra
  elseif ($partes[0] -eq 'icone')  { $resposta = Get-Icone $linha.Substring(6).Trim() }
  elseif ($partes[0] -eq 'foto')   { $resposta = Get-FotoReduzida $linha.Substring(5).Trim() 1600 }
  else { $resposta = @{ ok = $false; error = "pedido desconhecido: $($partes[0])" } }
  # uma linha de JSON por pedido: o agent le exatamente uma linha de volta.
  # Acentos viram \uXXXX porque o PowerShell 5.1 escreve a saida na codepage do
  # console, e um titulo com acento chegaria corrompido do outro lado.
  $json = $resposta | ConvertTo-Json -Compress -Depth 5
  $sb = New-Object System.Text.StringBuilder
  foreach ($ch in $json.ToCharArray()) {
    if ([int]$ch -gt 126) { $null = $sb.AppendFormat('\u{0:x4}', [int]$ch) }
    else { $null = $sb.Append($ch) }
  }
  Write-Output $sb.ToString()
}
