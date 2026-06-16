Add-Type -AssemblyName System.Drawing

$outPath = Join-Path (Get-Location) "llm_inference_flow.png"
$width = 2200
$height = 1500

$bmp = New-Object System.Drawing.Bitmap $width, $height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit

$bg = [System.Drawing.Color]::FromArgb(248, 250, 252)
$ink = [System.Drawing.Color]::FromArgb(15, 23, 42)
$muted = [System.Drawing.Color]::FromArgb(71, 85, 105)
$line = [System.Drawing.Color]::FromArgb(100, 116, 139)
$blue = [System.Drawing.Color]::FromArgb(219, 234, 254)
$blueBorder = [System.Drawing.Color]::FromArgb(37, 99, 235)
$green = [System.Drawing.Color]::FromArgb(220, 252, 231)
$greenBorder = [System.Drawing.Color]::FromArgb(22, 163, 74)
$amber = [System.Drawing.Color]::FromArgb(254, 243, 199)
$amberBorder = [System.Drawing.Color]::FromArgb(217, 119, 6)
$purple = [System.Drawing.Color]::FromArgb(243, 232, 255)
$purpleBorder = [System.Drawing.Color]::FromArgb(126, 34, 206)
$rose = [System.Drawing.Color]::FromArgb(255, 228, 230)
$roseBorder = [System.Drawing.Color]::FromArgb(225, 29, 72)
$white = [System.Drawing.Color]::White

$g.Clear($bg)

$titleFont = New-Object System.Drawing.Font "Microsoft YaHei UI", 34, ([System.Drawing.FontStyle]::Bold)
$sectionFont = New-Object System.Drawing.Font "Microsoft YaHei UI", 18, ([System.Drawing.FontStyle]::Bold)
$font = New-Object System.Drawing.Font "Microsoft YaHei UI", 16, ([System.Drawing.FontStyle]::Regular)
$smallFont = New-Object System.Drawing.Font "Microsoft YaHei UI", 13, ([System.Drawing.FontStyle]::Regular)

$titleBrush = New-Object System.Drawing.SolidBrush $ink
$mutedBrush = New-Object System.Drawing.SolidBrush $muted
$arrowPen = New-Object System.Drawing.Pen $line, 4
$arrowPen.CustomEndCap = New-Object System.Drawing.Drawing2D.AdjustableArrowCap 7, 7

function Draw-Box {
    param(
        [int]$x, [int]$y, [int]$w, [int]$h,
        [string]$title, [string]$body,
        [System.Drawing.Color]$fill,
        [System.Drawing.Color]$border
    )
    $rect = New-Object System.Drawing.Rectangle $x, $y, $w, $h
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $r = 18
    $path.AddArc($x, $y, $r, $r, 180, 90)
    $path.AddArc($x + $w - $r, $y, $r, $r, 270, 90)
    $path.AddArc($x + $w - $r, $y + $h - $r, $r, $r, 0, 90)
    $path.AddArc($x, $y + $h - $r, $r, $r, 90, 90)
    $path.CloseFigure()
    $g.FillPath((New-Object System.Drawing.SolidBrush $fill), $path)
    $g.DrawPath((New-Object System.Drawing.Pen $border, 3), $path)

    $titleRect = New-Object System.Drawing.RectangleF ($x + 18), ($y + 14), ($w - 36), 30
    $bodyRect = New-Object System.Drawing.RectangleF ($x + 18), ($y + 50), ($w - 36), ($h - 62)
    $g.DrawString($title, $sectionFont, $titleBrush, $titleRect)
    $g.DrawString($body, $smallFont, $mutedBrush, $bodyRect)
}

function Draw-Arrow {
    param([int]$x1, [int]$y1, [int]$x2, [int]$y2)
    $g.DrawLine($arrowPen, $x1, $y1, $x2, $y2)
}

function Draw-Label {
    param([string]$text, [int]$x, [int]$y)
    $g.DrawString($text, $font, $mutedBrush, (New-Object System.Drawing.PointF $x, $y))
}

$g.DrawString("大模型推理完整链路", $titleFont, $titleBrush, (New-Object System.Drawing.PointF 70, 45))
$g.DrawString("从用户 Prompt 到 Prefill、KV Cache、Decode 循环、Detokenizer 返回文本", $font, $mutedBrush, (New-Object System.Drawing.PointF 72, 104))

$nodes = @(
    @{x=70;y=180;w=260;h=115;t="用户请求";b="Prompt / Messages`n系统提示、历史对话、用户输入";f=$blue;bd=$blueBorder},
    @{x=390;y=180;w=260;h=115;t="API Server";b="OpenAI-compatible endpoint`n解析 temperature / stream 等参数";f=$blue;bd=$blueBorder},
    @{x=710;y=180;w=260;h=115;t="Tokenizer";b="文本切成 tokens`n再映射为 token IDs";f=$blue;bd=$blueBorder},
    @{x=1030;y=180;w=290;h=115;t="Scheduler / Batching";b="请求排队、连续批处理`n合并多个用户请求";f=$green;bd=$greenBorder},
    @{x=1380;y=180;w=260;h=115;t="GPU Worker";b="执行模型前向计算`n管理 batch 与设备资源";f=$green;bd=$greenBorder}
)

foreach ($n in $nodes) { Draw-Box $n.x $n.y $n.w $n.h $n.t $n.b $n.f $n.bd }
Draw-Arrow 330 237 390 237
Draw-Arrow 650 237 710 237
Draw-Arrow 970 237 1030 237
Draw-Arrow 1320 237 1380 237

Draw-Box 70 405 300 125 "Embedding Lookup" "用 token id 查 embedding 表`n得到每个 token 的初始向量" $amber $amberBorder
Draw-Box 430 405 300 125 "位置编码" "RoPE / Position Encoding`n让模型知道 token 的相对位置" $amber $amberBorder
Draw-Box 790 405 300 125 "Prefill 阶段" "一次性处理完整 prompt`n并生成 prompt 的 K/V" $purple $purpleBorder
Draw-Box 1150 405 300 125 "Transformer Layers" "多层重复：Attention + MLP`nResidual + LayerNorm" $purple $purpleBorder
Draw-Box 1510 405 300 125 "写入 KV Cache" "保存历史 token 的 K/V`n后续 decode 直接复用" $rose $roseBorder

Draw-Arrow 1510 295 220 405
Draw-Arrow 370 467 430 467
Draw-Arrow 730 467 790 467
Draw-Arrow 1090 467 1150 467
Draw-Arrow 1450 467 1510 467

Draw-Box 230 695 300 135 "Self-Attention" "生成 Q/K/V`nQK 计算分数，softmax 后加权汇总 V" $purple $purpleBorder
Draw-Box 590 695 300 135 "MLP / FFN" "非线性特征加工`n扩展维度再投影回 hidden size" $purple $purpleBorder
Draw-Box 950 695 300 135 "最后 hidden state" "每个 token 的上下文化向量`n最后位置用于预测下一个 token" $amber $amberBorder
Draw-Box 1310 695 300 135 "LM Head + Logits" "映射到词表分数`n得到每个候选 token 的概率基础" $amber $amberBorder
Draw-Box 1670 695 300 135 "Sampling" "greedy / top-p / top-k / temperature`n选出下一个 token" $green $greenBorder

Draw-Arrow 1300 530 380 695
Draw-Arrow 530 762 590 762
Draw-Arrow 890 762 950 762
Draw-Arrow 1250 762 1310 762
Draw-Arrow 1610 762 1670 762

Draw-Box 320 1015 330 135 "Decode 循环" "每次只处理新生成的一个 token`n直到 EOS / stop / max_tokens" $green $greenBorder
Draw-Box 730 1015 330 135 "读取历史 KV Cache" "当前 Q 关注所有历史 K/V`n上下文越长，读取越重" $rose $roseBorder
Draw-Box 1140 1015 330 135 "写入新 K/V" "把新 token 的 K/V 追加到 cache`n供下一步生成继续使用" $rose $roseBorder
Draw-Box 1550 1015 330 135 "Detokenizer" "token IDs 转回文本`n流式返回或完整返回" $blue $blueBorder

Draw-Arrow 1820 830 485 1015
Draw-Arrow 650 1082 730 1082
Draw-Arrow 1060 1082 1140 1082
Draw-Arrow 1470 1082 1550 1082
Draw-Arrow 1305 1015 1800 830

Draw-Box 70 1255 2020 135 "GPU HBM 高带宽显存" "存放模型权重、embedding 表、attention / MLP 权重、KV cache、激活值、logits 和临时 buffer。Prefill 更偏计算密集，Decode 常被 HBM 带宽和 KV cache 访问限制。" $white ([System.Drawing.Color]::FromArgb(51, 65, 85))

Draw-Arrow 1780 530 1780 695
Draw-Arrow 1675 530 895 1015
Draw-Label "KV cache 主要驻留在 HBM" 1515 575
Draw-Label "Decode 会反复读历史 K/V，并写入新 K/V" 690 955

$bmp.Save($outPath, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose()
$bmp.Dispose()

Write-Output $outPath
