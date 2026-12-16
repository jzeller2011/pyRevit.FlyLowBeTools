# Print Set: shipped .NET libraries

Loaded by `../pdf_ops.py` (IronPython, Revit 2025 / .NET 8) to join sheet PDFs into the master sets. Copied unchanged from the NuGet packages below (`lib/net8.0/`).

| File | Package | Version | Licence |
| --- | --- | --- | --- |
| PdfSharp.dll, PdfSharp.Shared.dll, PdfSharp.System.dll, PdfSharp.Cryptography.dll | [PDFsharp](https://www.nuget.org/packages/PDFsharp/6.2.4) | 6.2.4 | MIT |
| Microsoft.Extensions.Logging.Abstractions.dll | [Microsoft.Extensions.Logging.Abstractions](https://www.nuget.org/packages/Microsoft.Extensions.Logging.Abstractions/8.0.3) | 8.0.3 | MIT |
| Microsoft.Extensions.DependencyInjection.Abstractions.dll | [Microsoft.Extensions.DependencyInjection.Abstractions](https://www.nuget.org/packages/Microsoft.Extensions.DependencyInjection.Abstractions/8.0.2) | 8.0.2 | MIT |

**Do not upgrade PDFsharp past 6.2.x without checking the licence.** PDFsharp 6.5.0 on NuGet is published under AGPL-3.0, which this extension can't use. 6.2.4 is the last MIT release checked (2026-12-11).

SHA-256:

```
a30a1c39e942a6c7f33f451257f26e9a8856d389ef98031971711a7c77123d82  PdfSharp.dll
b3ed534cae06d4b2129d1242fa52d57effa4f06883c3b959c18966de7ce8a264  PdfSharp.Shared.dll
6d9accdbf73f4c8f79e60b91764b34e25f0ed207820c62da1112980ad32b6f82  PdfSharp.System.dll
f6579034356bac7aa6589741285bd2c025df5954414280943ea214826461f08b  PdfSharp.Cryptography.dll
bb853130f5afaf335be7858d661f8212ec653835100f5a4e3aa2c66a4d4f685d  Microsoft.Extensions.Logging.Abstractions.dll
67fa4325000db017dc0c35829b416f024f042d24efb868bcf17a895ee6500a93  Microsoft.Extensions.DependencyInjection.Abstractions.dll
```

## PdfPig (pdfpig/, Print Set v0.8)

Reads the words on each page, with their positions, so sheet numbers in the text can be linked (Links setting "Find sheet numbers"). PDFsharp can't read text positions.

| File | Package | Version | Licence |
| --- | --- | --- | --- |
| UglyToad.PdfPig.dll, .Core, .Tokens, .Tokenization, .Fonts | [PdfPig](https://www.nuget.org/packages/PdfPig/0.1.16) | 0.1.16 | Apache-2.0 ([LICENSE.txt](pdfpig/LICENSE.txt)) |

The net8.0 build has no dependencies outside .NET. DocumentLayoutAnalysis and Package from the same package aren't needed and aren't shipped. If the folder is missing, masters are still built, without links from text, and the report says so.

SHA-256:

```
35995ff06a995fff5237b25b992becea340d2a85af444f0f5cac6b39dc75af1c  UglyToad.PdfPig.Core.dll
f1b8263824330714b9cb7d0876c12103e3af913f9474bc55ced078b5d5e56506  UglyToad.PdfPig.Fonts.dll
21f8d67bbe60f00f9f6b1bfc347c03db4606338a008e8d9d1dcf1073be7020d2  UglyToad.PdfPig.Tokenization.dll
75a1e796a4a25d0dc116b94e4a1bdd4ad1c3785bab362b911d6d26043856fa38  UglyToad.PdfPig.Tokens.dll
76b49537658d3ec0a56e33c9551c115136ea71ad3866815c24b34370b1d3861a  UglyToad.PdfPig.dll
```
