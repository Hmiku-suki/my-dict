# Google Play 上架与打包指南

本工程已完成 Google Play 个人开发者上架所需的代码与构建适配：

- `compileSdk` 与 `targetSdk` 均已升级至 **36（Android 16）**，符合 2026 年 8 月 31 日后的新规要求。
- 适配 Android 15/16 强制 Edge-to-Edge（`WindowInsets` 避让状态栏、刘海、导航栏与软键盘，同步深浅色系统栏图标对比度）、预测性返回（`enableOnBackInvokedCallback="true"`）与自适应启动图标（`mipmap-anydpi-v26`）。
- 支持通过 `keystore.properties` 或环境变量自动签名 **Android App Bundle（`.aab`）** 与 **APK**，且在 AAB 中保留全部语言资源（`language.enableSplit = false`）和未压缩只读词库 `trilingual.syd`。
- 提供公开三语隐私政策：[docs/privacy-policy.md](privacy-policy.md)（应用内「关于 → 隐私说明」亦可离线查阅）。

## 1. 生成正式发布上传密钥（Upload Keystore）

请在本机妥善生成并**永久备份**（切勿提交到 Git 仓库）：

```sh
keytool -genkeypair -v -keystore sanyu-upload.jks -storetype PKCS12 \
  -alias sanyu-upload -keyalg RSA -keysize 2048 -validity 10000
```

在仓库根目录新建 `keystore.properties`（已被 `.gitignore` 忽略）：

```properties
storeFile=sanyu-upload.jks
storePassword=你的密钥库密码
keyAlias=sanyu-upload
keyPassword=你的密钥密码
```

或在 CI 中配置环境变量：`SANYU_KEYSTORE_FILE`、`SANYU_KEYSTORE_PASSWORD`、`SANYU_KEY_ALIAS`、`SANYU_KEY_PASSWORD`。

## 2. 构建并校验 Google Play AAB 与 APK

确保 `build/lexicon/assets/` 已就绪（可通过 `python3 tools/replay_fixed_core.py SanYu-v1.1.0-lexicon.zip` 或 `python3 tools/build_lexicons.py --fetch` 生成）：

```sh
./gradlew -PfullLexicon=true :app:bundleRelease :app:assembleRelease :app:testDebugUnitTest :app:testReleaseUnitTest
python3 tools/check_apk.py --full app/build/outputs/bundle/release/app-release.aab
python3 tools/check_apk.py --full app/build/outputs/apk/release/app-release.apk
```

签名后的 AAB 位于 `app/build/outputs/bundle/release/app-release.aab`（完整离线包约 107 MiB，低于 Google Play 基础模块 200 MB 上限）。

## 3. GitHub Actions 自动构建与发布 Release

仓库已配置 [.github/workflows/release.yml](../.github/workflows/release.yml)。在 GitHub 仓库 `Settings → Secrets and variables → Actions` 中可选配置以下 4 个 Secret（用于正式签名）：

- `ANDROID_KEYSTORE_BASE64`（`base64 -w0 sanyu-upload.jks`）
- `ANDROID_KEYSTORE_PASSWORD`
- `ANDROID_KEY_ALIAS`
- `ANDROID_KEY_PASSWORD`

推送 `v*` 标签或在 Actions 页面手动触发 **Release Android App** 工作流，即可自动执行全量测试、构建并上传 `SanYu-<tag>.apk`、`SanYu-<tag>.aab`、`SanYu-<tag>-lexicon.zip` 与 `SHA256SUMS.txt` 到 GitHub Releases。

## 4. Google Play Console 上架核对清单（个人开发者）

1. **账号注册与验证**：在 [Google Play Console](https://play.google.com/console) 注册个人账号，支付一次性 \$25 费用，完成实名身份、地址与安卓真机核验。
2. **创建应用**：填写应用名称、默认语言、免费/付费属性（免费应用发布后不可转为付费）；首次上传 AAB 后 `applicationId`（`cn.sanyu.dictionary`）永久锁定。
3. **Play App Signing**：首次上传 `.aab` 时启用 Google Play 应用签名。
4. **隐私政策与数据安全（Data Safety）**：
   - 隐私政策网址填写：`https://github.com/Hmiku-suki/my-dict/blob/main/docs/privacy-policy.md`
   - 数据安全表单选择「不收集、不共享任何用户数据」。
5. **商店详情与分级**：准备 512×512 图标、1024×500 置顶图、至少 2 张手机截图，并完成 IARC 内容分级、受众、无广告等声明。
6. **12 人 × 14 天封闭测试**（2023-11-13 后新注册的个人账号必填）：
   - 在 **封闭测试（Closed testing）** 轨道发布 AAB；
   - 邀请至少 12 名真实测试人员（建议 15–20 人防中途退出）接受邀请并在真机安装，**连续保持 14 天**；
   - 满 14 天后提交正式版访问权限（Production access）问卷，审核通过（通常 ≤7 天）即可正式发布至 Production 轨道。
