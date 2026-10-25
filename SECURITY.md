# 安全说明

## 数据与隐私

- KeyClicker 是**纯本地** Windows 程序：不联网、不采集、不上传任何数据。
- 程序只在用户点击「录入」期间临时挂载键盘钩子，录入结束立即卸载；按键不落盘、不外发。
- 配置文件 `clicker_config.json` 只保存在本机（exe 同目录或 `%APPDATA%\KeyClicker`），
  已在 `.gitignore` 中忽略，不会进入仓库或 Release 资产。

## 未签名程序与 SmartScreen

Release 中的 exe 默认**未做代码签名**。Windows SmartScreen 可能提示
「Windows 已保护你的电脑」，这是信誉提示，不等于查杀结果。请：

- 只从本仓库的 Releases 页面下载，并用同页的 `.sha256` 核对文件；
- 确认无误后点「更多信息 → 仍要运行」；
- 如果单文件版报 `Could not create temporary directory!`，改用
  `KeyClicker-portable.zip`（目录版启动时不解包到 `%TEMP%`）；
- 不要把关闭杀毒软件作为长期方案。代码签名能建立发布者身份，但 **OV / EV 首次下载仍可能提示**，信誉需要积累；**官方保证无 SmartScreen 的是 Microsoft Store（MSIX）或源码运行**；
  仓库的 Release 工作流已内置可选 PFX 签名，配置两个 Secret 后会自动签名并校验，
  未配置时发布未签名版，SmartScreen 仍可能出现；
- 不想签名时可从源码运行（使用 Python 官方签名解释器，不触发本程序的 SmartScreen）。

## 报告问题

如果发现安全问题，请不要在公开 Issue 中贴出 token、证书、个人路径或配置文件内容；
可以先只描述复现步骤和影响范围。

## 发布凭据

Release 工作流只使用 GitHub 自动签发的 `GITHUB_TOKEN`，不需要额外的 API Key。
可选的代码签名配置见 [RELEASING.md](RELEASING.md)。
