# DSH Hello — Python 写 iOS App 的 CI 测试工程

目的：验证这条链路是否跑通

```
Windows 写代码 -> git push 到 GitHub -> macOS runner 自动编译
-> 下载未签名 IPA -> Windows 用 Sideloadly + 免费 Apple ID + USB 装到 iPhone
```

## 工程内容

- `pyproject.toml`：Briefcase 0.4.8 工程（BeeWare / Toga，iOS 依赖 `toga-iOS~=0.6.0`）
- `src/dshhello/app.py`：Toga 界面 + 通过 Rubicon-ObjC 调 `UIDevice`（验证能访问 iOS SDK）
- `.github/workflows/ios-ci.yml`：在免费 `macos-latest` runner 上构建未签名 IPA 并上传 artifact

## 第一次推送（Windows）

1. 在 GitHub 新建一个 **public** 仓库（public 仓库的 macOS runner 免费不限时长），例如 `dsh-ios-ci-test`，不要勾选 README。
2. 在 `D:\script\Xcode` 打开终端执行：

```powershell
git init -b main
git add .
git commit -m "first: Briefcase iOS CI smoke test"
git remote add origin https://github.com/<你的用户名>/dsh-ios-ci-test.git
git push -u origin main
```

首次 push 会弹出浏览器登录 GitHub（Git Credential Manager）。

## 看结果、下载 IPA

- GitHub 仓库页面 -> **Actions** -> `ios-ci` -> 最新一次运行；
- 绿色通过后，页面底部 **Artifacts** 下载 `dshhello-unsigned-ipa`（zip，解压得到 `dshhello-unsigned.ipa`）；
- 如果失败：点进失败步骤看日志，`Runner info` 看 runner 环境，`Briefcase create iOS` / `Build unsigned IPA` 是主要排错点。

## 拿到 IPA 之后（Windows + USB + 免费 Apple ID）

1. 安装 **iTunes**（从 apple.com 官网下载的桌面版，不要 Microsoft Store 版，为了 USB 驱动）；
2. 安装 **Sideloadly**：把 IPA 拖进去 -> 填免费 Apple ID（开 2FA 的话用 App 专用密码）-> Start；
3. iPhone：信任电脑；iOS 16+ 按提示到 设置 -> 隐私与安全性 -> 开发者模式 打开并重启；
4. 设置 -> 通用 -> VPN 与设备管理 -> 信任你的开发者证书；
5. 打开 App：界面显示 `Native SDK: iOS x.y`，点按钮计数 +1 说明 Toga + Rubicon-ObjC 都正常；
6. 免费签名 7 天过期，重复 Sideloadly 即可（或装 AltStore 自动续签）。

## 注意

- 免费账号限制：7 天签名、最多 3 个自签 App、无 TestFlight / 推送等能力；
- 本仓库只用来验证 CI 编译链路；正式项目换自己的 bundle id / 名称后同理；
- `.tools-briefcase/`、`.gen*/` 只是本地生成项目用的临时目录，已被 .gitignore 忽略。
