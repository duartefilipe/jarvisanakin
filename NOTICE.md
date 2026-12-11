# Origem e créditos

O jarvisAnakin é inspirado no **PhoneBox**, distribuído sob licença MIT.
De lá vieram a ideia de painel, o modelo de pareamento por QR code, a organização
de widgets em categorias e **a aparência das telas** — a paleta, as medidas e as
formas foram reproduzidas a partir da interface dele, para quem já usa o PhoneBox
não precisar reaprender nada.

O código deste projeto é escrito do zero, em Python e JavaScript, com arquitetura
diferente: server + agent no modelo do Zabbix, e widgets descritos pelo server em
vez de compilados dentro do aplicativo.

```
MIT License

Copyright (c) 2026 Ersin KOÇ

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

A licença MIT permite derivar e modificar, exigindo apenas que este aviso de
copyright seja preservado — é o que este arquivo faz.

## Modelos de voz do aplicativo

A palavra de ativação ("Jarvis") roda no celular com modelos de terceiros, em
`app/app/src/main/assets/oww/`:

- `melspectrogram.onnx` e `embedding_model.onnx` — do projeto
  [openWakeWord](https://github.com/dscripka/openWakeWord), de David Scripka,
  sob a licença Apache 2.0.
- `jarvis_v1.onnx` — da coleção
  [home-assistant-wakewords-collection](https://github.com/fwartner/home-assistant-wakewords-collection),
  sob a licença MIT.
