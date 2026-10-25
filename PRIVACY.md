# 隐私政策 / Privacy Policy

**KeyClicker（键盘连点器）不联网、不收集、不上传任何个人数据。**

KeyClicker is a local-only Windows application. It does not collect, transmit,
sell, or share personal data, and it contains no analytics, telemetry, crash
reporting, advertising, or network functionality.

## 本地保存的数据

程序只在本地保存以下配置，用于恢复任务和界面状态：

- 任务类型、按键名、间隔、定时序列；
- 配置页名称；
- 可选的窗口匹配关键词（可能包含窗口标题）；
- 主题选择。

这些数据保存在程序同目录的 `clicker_config.json`，或程序目录不可写时的
`%APPDATA%\KeyClicker\config.json`。它们**不会被上传**，也不会发送给任何第三方。
删除该文件即可清除全部本地配置。

## 键盘钩子

只有在用户点击「录入」期间，程序才会临时挂载键盘钩子；录入结束立即卸载。
按键事件用于界面录入，**不记录、不落盘、不外发**。

## 外部链接

程序本身不发起网络请求。README / Release 页面中的链接由 GitHub 托管。

## 联系方式

如有隐私相关问题，请在 GitHub Issues 中反馈：

<https://github.com/PinkYunXi/keyclicker/issues>

最后更新：2026-10-25
