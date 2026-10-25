# 发布 Release（不需要任何密钥）

> **结论先说：推到 GitHub 并自动发 Release，不需要你提供任何 API Key / PAT / 密码。**
> 工作流使用的是 GitHub 为每次运行自动签发的 `GITHUB_TOKEN`，它只在这个
> 仓库、这次运行内有效，权限由 `.github/workflows/release.yml` 里的
> `permissions: contents: write` 控制。你不需要把它填到任何地方。

## 1. 需要准备的东西

| 项目 | 是否必需 | 说明 |
| --- | --- | --- |
| GitHub 仓库写权限 | 是 | 你已经拥有（`PinkYunXi/keyclicker`） |
| `GITHUB_TOKEN` | **否（自动提供）** | GitHub Actions 自动注入，不要手动创建、不要提交到仓库 |
| 代码签名证书 | 否 | 想建立稳定的发布者身份 / 长期信誉时使用；不保证首次下载无提示，见第 5 节 |
| PyPI / npm 等平台令牌 | 否 | 本项目不发包到这些平台 |
| 任何第三方 API Key | 否 | 程序纯本地运行，不联网、不调用外部 API |

## 2. 标准发布流程（推荐）

版本号在 `keyclicker.py` 的 `__version__`，当前为 `1.3.0`。

```bash
# 1. 确认版本号、测试、构建都通过
python -m unittest discover -s tests -v
python -m PyInstaller --noconfirm KeyClicker.spec
python -m PyInstaller --noconfirm --workpath build-portable --distpath dist KeyClicker-portable.spec

# 2. 提交并推送主分支
# 先看 git status，确认没有把 clicker_config.json / 个人文件加进来
git add -u
git add .github docs/RELEASING.md SECURITY.md tools/make_screenshots.py \
        KeyClicker-portable.spec version_info.txt
git commit -m "release: v1.3.0"
git push origin main

# 3. 打 tag 并推送（这一步才会触发 Release 工作流）
git tag -a v1.3.0 -m "KeyClicker v1.3.0"
git push origin v1.3.0
```

推送 tag 后，GitHub Actions 会自动：

1. 在 `windows-latest` 上安装依赖并跑完 143 个测试；
2. 校验 tag 与 `keyclicker.__version__` 完全一致（`v1.3.0` ↔ `1.3.0`）；
3. 用 `KeyClicker.spec` 打包单文件 `KeyClicker.exe`；
4. 用 `KeyClicker-portable.spec` 打包目录版，并压缩为 `KeyClicker-portable.zip`；
5. 分别为两个产物生成 `.sha256`；
6. 创建 GitHub Release，上传两个产物与两份校验文件，并自动生成 Release Notes。

整个过程不需要你在仓库 Settings 里添加任何 Secret。

## 3. 只构建、不发布

打开 **Actions → Release → Run workflow**，选择分支后运行：

- 会跑测试并打包；
- 产物在本次运行的 **Artifacts → KeyClicker-windows-x64**；
- 因为没有 tag，不会创建 Release。

适合先在正式发版前验证打包结果。

## 4. 发布后自检

- Release 页面应有四个资产：
  `KeyClicker.exe`、`KeyClicker.exe.sha256`、
  `KeyClicker-portable.zip`、`KeyClicker-portable.zip.sha256`
- 下载后核对哈希（以单文件为例，目录版同理）：

  ```powershell
  Get-FileHash .\KeyClicker.exe -Algorithm SHA256
  Get-Content .\KeyClicker.exe.sha256
  ```

  两行哈希应一致。
- 如果已配置代码签名，可再核对签名：
  ```powershell
  Get-AuthenticodeSignature .\KeyClicker.exe | Format-List Status,SignerCertificate
  ```
  `Status` 应为 `Valid`。
- 首次运行建议右键「以管理员身份运行」（全局键盘钩子需要权限，见 README FAQ）。

### 单文件版报 `Could not create temporary directory!`

这不是 Python 字典 / 配置 bug，而是 PyInstaller 单文件版把自己解包到
`%TEMP%\_MEIxxxxx` 时失败，常见于安全软件拦截临时目录写入、`TEMP` 指向
不可写路径或磁盘空间不足。处理顺序：

1. **优先改用 `KeyClicker-portable.zip`**：解压整个文件夹后运行，启动时不解包到 `%TEMP%`；
2. 检查 `%TEMP%` / `%TMP%` 是否存在、是否可写、磁盘空间是否足够；
3. 把 exe 放到 `C:\KeyClicker\` 这类简单路径再试；
4. 在安全软件里为这个 exe 添加信任 / 提交误报，而不是长期关闭防护。

### SmartScreen 提示「Windows 已保护你的电脑」

这是**未签名 exe** 的信誉提示，不等于查杀。SmartScreen 只看签名与下载信誉，
**改代码、换打包格式、加版本资源都无法消除它**。临时继续使用：点
「更多信息 → 仍要运行」。

> **为什么旧版不弹？** 旧版 v1.2.4 同样未签名（实测 `NotSigned`，257 次下载）。
> SmartScreen 按文件哈希与下载信誉评估；旧文件可能已积累信誉、本机已放行，
> 或下载方式没有 MOTW。重新构建会改变哈希，新文件从零评估。
> 仅用于你确认过的本地文件，可以右键属性 → 解除锁定，或
> `Unblock-File .\KeyClicker.exe`；这不能作为面向用户的发布方案。

## 5. 可选：代码签名与 SmartScreen

**不签名无法保证消除 SmartScreen。** 对个人开源项目，最简单的顺序是：

1. **已有可导出的 PFX**：直接配下面两个 Secret，用仓库现有工作流（最省事）；
2. **没有证书**：申请 **SignPath Foundation** 免费开源签名（无需个人身份验证，
   私钥在 HSM，GitHub Actions 集成；需审核，发布者显示 SignPath Foundation）；
3. 需要以自己的名义发布，再考虑 OV / EV 证书。

可选路径：

| 方式 | 效果 / 条件 |
| --- | --- |
| EV 代码签名证书 | 签名身份稳定，但**首次下载仍可能提示**；微软 2024 起不再保证即时信任；付费，需身份 / 企业验证 |
| OV 代码签名证书 | 显示发布者；新版本仍可能需要下载量积累信誉；付费 |
| SignPath Foundation | 面向开源项目的免费代码签名，需申请与审核 |
| 其他 CA 的 OV / 开源优惠证书 | 需询价、身份验证；部分渠道的开源项目可能已停办，先确认 |
| Microsoft Store（MSIX） | **官方保证无 SmartScreen**（商店重新签名）；需 MSIX 打包 / 审核，键盘钩子与管理员权限可能受限 |
| 从源码运行 | 用已签名的 Python 解释器启动，不触发 SmartScreen；用户需安装 Python |

**仓库已内置可选签名步骤。** 在 **Settings → Secrets and variables → Actions**
配置下面两个 Secret 后，工作流会在打包 zip / 计算 SHA-256 **之前**签名
`KeyClicker.exe` 与便携目录里的 `KeyClicker.exe`，并用
`Get-AuthenticodeSignature` 校验；不配置则自动跳过，继续发布未签名版。

| Secret 名称 | 内容 | 是否必需 |
| --- | --- | --- |
| `WINDOWS_CERT_PFX_BASE64` | PFX 证书文件的 Base64 文本 | 否 |
| `WINDOWS_CERT_PASSWORD` | PFX 导出密码 | 否 |

### PFX 从哪来？

**PFX / P12 不是本项目生成的**，它是代码签名证书的「证书 + 私钥」导出格式。
没有购买或申请证书，就没有 PFX；不要去找一个“通用 PFX”。

- **没有证书**：先走 SignPath Foundation（免费、无需 PFX），或购买 OV 证书；
- **证书已装在本机**：`certmgr.msc`（当前用户）或 `certlm.msc`（本机）→
  「个人」→「证书」→ 找到 Code Signing 证书 → 右键 →「所有任务」→「导出」→
  选择「是，导出私钥」→ PFX → 设置密码；
- **PowerShell 导出**：

  ```powershell
  Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
    Format-List Subject, Thumbprint, HasPrivateKey

  $cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
    Select-Object -First 1
  Export-PfxCertificate -Cert $cert -FilePath .\codesign.pfx `
    -Password (Read-Host -AsSecureString "PFX password")
  ```

  如果 `HasPrivateKey=False`，或导出时「导出私钥」是灰的，说明私钥不可导出
  （常见于 USB Token / 云 HSM / EV 证书），这种证书无法生成 PFX；
- **只有 `.cer`**：那只是公钥证书，没有私钥，不能签名；
- **只有 PEM 私钥 + 证书**：可以用 OpenSSL 合成 PFX：

  ```bash
  openssl pkcs12 -export -out codesign.pfx \
    -inkey private.key -in cert.pem -certfile chain.pem
  ```

- **自签名 PFX** 可以用 PowerShell 的 `New-SelfSignedCertificate` 生成，
  但 SmartScreen 仍然不认，**只能用于测试签名流程，不能用于发布**。

生成 Base64（不要把输出贴到聊天）：

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("codesign.pfx")) | Set-Clipboard
```

> 购买证书前先问清楚：是否签发给个人、是否可导出 PFX、是否支持 CI 签名。
> EV 证书通常是硬件令牌或云 HSM，不能导出 PFX。

- Secret 只在 Actions 运行时注入，不会出现在日志、仓库或 Release 资产里；
- 签名失败或 `Get-AuthenticodeSignature` 不是 `Valid` 时，发布工作流会直接失败；
- **EV 证书常以硬件令牌 / 云 HSM 交付，未必能导出 PFX**；CI 签名前先确认证书可导出，
  否则需要改用 SignPath、Azure Trusted Signing 等云端签名服务；
- **OV / EV 首次下载都可能提示，信誉需要积累；EV 自 2024 起也不再保证即时信任**（官方说明：<https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation>）；
- 没有证书时，最稳妥的“零提示”分发方式是源码运行；exe 只能点「更多信息 → 仍要运行」；
- **不要建议用户关闭 SmartScreen / Defender 来绕过。**

Defender 的病毒误报（不是 SmartScreen）可以提交：
<https://www.microsoft.com/en-us/wdsi/filesubmission>

## 6. 安全红线

- **不要把任何 token / 私钥 / 密码贴到聊天、Issue、PR、提交信息或代码里。**
- 本仓库已忽略 `clicker_config.json`（它只属于你的本机配置，可能含窗口标题等工作信息）。
- 工作流只使用 `GITHUB_TOKEN`，没有 `pull_request_target`，没有执行外部下载脚本。
- 如果 token 意外泄露：立刻在 GitHub **Settings → Developer settings → Personal access tokens**
  撤销，并检查仓库 Actions 运行记录。
- 程序本身不联网、不采集、不上传任何数据；Release 产物也不包含用户配置。

## 7. 常见问题

**Q：我需要给你一个 PAT 吗？**
A：不需要。推送和打 tag 使用你自己的 GitHub 登录凭据（HTTPS / SSH / `gh` 均可）；
CI 里用自动的 `GITHUB_TOKEN`。不要把 PAT 发给任何人，包括我。

**Q：签名需要把 PFX / 密码发给你吗？**
A：不需要，也不要发。你只在 GitHub **Settings → Secrets and variables → Actions**
里添加 `WINDOWS_CERT_PFX_BASE64` / `WINDOWS_CERT_PASSWORD`，工作流会自行注入。

**Q：签名后 SmartScreen 一定消失吗？**
A：不保证。OV / EV 首次下载仍可能提示，信誉需要积累（EV 自 2024 起也不再即时）。官方唯一保证无提示的是 Microsoft Store（MSIX，商店重新签名）或源码运行。

**Q：单文件版和目录版怎么选？**
A：网络/权限受限、杀软敏感、或单文件版报 `Could not create temporary directory!` 时，
用目录版 `KeyClicker-portable.zip`（启动时不解包到 `%TEMP%`）；只想拿一个文件时用单文件 exe。两者功能完全一致。

**Q：SmartScreen 提示会自己消失吗？**
A：不会。未签名 exe 需要代码签名和下载信誉积累；发布页提供 SHA-256，
用户核对后可点「更多信息 → 仍要运行」。不要建议用户关闭 Defender。

**Q：想改发布触发方式？**
A：编辑 `.github/workflows/release.yml` 的 `on:` 段；当前是 tag 推送 `v*` 和手动触发。
