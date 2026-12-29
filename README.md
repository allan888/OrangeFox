# iQOO Neo9 Pro (PD2339 / MT6989) OrangeFox R12.0 Recovery

基于 OrangeFox `fox_12.1`（R12.0 Alpha）与 TWRP 12.1 清单移植至 **iQOO Neo9 Pro（PD2339 / V2339A，联发科 MT6989，Android 16 / OriginOS，vendor_boot v4）**，已完成真机冷启验证。

## 已验证功能

1. **触摸正常工作**：
   - 将原厂 `libc++.so` 隔离放置于 `/vendor/lib64/vts-runtime/libc++.so`，通过 `LD_LIBRARY_PATH` 提供给 `vts_app_recovery` 与 `vtsthp`，避免与 OrangeFox 自带 `libc++.so` 符号冲突。
   - 在设备树与 `prepdecrypt.sh` 中补齐 `ro.vendor.vivo.product.model=PD2339` / `ro.vivo.product.model=PD2339`，并启动 `vts_app_recovery --start` / `--update` / `--addpanel` / `--property-set` 与 `vtsthpServiceRecovery0`。
2. **`/data` 解密正常工作（Android 16 + Trustonic KeyMint 3.0 + AIDL Gatekeeper）**：
   - 开启 `TW_INCLUDE_CRYPTO`、`TW_INCLUDE_CRYPTO_FBE`、`TW_INCLUDE_FBE_METADATA_DECRYPT`、`TW_USE_FSCRYPT_POLICY := 2` 与 `TARGET_USERIMAGES_USE_F2FS`。
   - `prepdecrypt.sh` 异步挂载当前槽位 `vendor`（只读 `/vendor_dec`）与 `persist`（`/mnt/vendor/persist`），动态同步 `ro.build.version.release` / `ro.build.version.security_patch` / `ro.vendor.build.security_patch`，修复 VINTF 清单兼容性，随后拉起 Trustonic `mcDriverDaemon`、`keymint@3.0-service.trustonic`、`gatekeeper-service.trustonic` 与 `keystore2`。
   - `init.recovery.mt6989.rc` 在 `on init` 执行 `install_keyring` 创建 `fscrypt` 会话密钥环。
   - [patch_vold_gk_aidl.py](patch_vold_gk_aidl.py) 为 `system/vold/Decrypt.cpp` 增加 AIDL `android.hardware.gatekeeper.IGatekeeper/default` 回退验证，并将 `Checkpoint.cpp` / `Decrypt.cpp` 中不存在的 HIDL 服务查找改为非阻塞 `tryGetService()`。
   - 真机冷启已验证元数据解密挂载 `/data`（F2FS）、锁屏图案解密主用户与 `/data/media/0`。
3. **正常重启回系统**：
   - `recovery.fstab` 采用标准 AOSP fstab v2 格式并包含 `/misc`，确保退出 Recovery / 重启系统时正确清除 `/misc` 中的 `boot-recovery` BCB 标记。
4. **中文界面与状态栏显示修复**：
   - 启用 `TW_EXTRA_LANGUAGES := true`、`TW_DEFAULT_LANGUAGE := zh_CN` 与 `FOX_USE_MISANS_FONTS=1`（默认简体中文 + MiSans 字体，支持繁中/英文切换）。
   - 将 `OF_SCREEN_H` 调整为 `2400`（适配 1260×2800 屏幕等比 1.1667x 缩放）、补齐状态栏安全边距，启用 `TW_USE_LEGACY_BATTERY_SERVICES := true`，并修复 `bootable/recovery/gui/battery.cpp` 中 `gr_blit` 宽高不匹配导致右上角电池图标撕裂/破碎的问题。
5. **完整分区备份支持（`twrp.flags`）**：
   - 补全 `system/etc/twrp.flags`，支持在备份页面勾选 `persist`、`persist_image`、联发科基带/IMEI 分区（`nvram`、`nvdata`、`nvcfg`、`protect1`/`protect2`、`proinfo`）、`modem`、`tee`、`boot`、`init_boot`、`vendor_boot`、`dtbo`、`vbmeta`、`logo`、`seccfg` 等，并在解密完成后自动卸载 `/mnt/vendor/persist` 以便随时备份 `persist`。
6. **KernelSU 模块管理与 ORS 管道死锁修复（[patch_recovery_fixes.py](patch_recovery_fixes.py)）**：
   - 修复 `gui.cpp` 中 `tw_busy != 0` 拒绝 ORS 命令时未重置 `orsout = NULL` 导致后续全部 `twrp xset` 永久阻塞的死锁问题，放行 `xset`，并调整 `ors_command_done()` 在关闭旧输出管道前先重建 FIFO 避免连续 `twrp xset` 竞态卡死；同时为 `rmmanager.xml` 的 `ksud -V` 增加 3 秒超时与 `/data/adb/ksud` 回退。

## 仓库结构

- `device/vivo/PD2339/`：PD2339 OrangeFox 设备树（含预编译 DTB、原厂触摸组件、Trustonic VINTF 清单及 `prepdecrypt.sh`）
- `patch_vold_gk_aidl.py`：`system/vold/Decrypt.cpp` AIDL Gatekeeper 补丁脚本
- `scripts/repack_vendor_boot.py`：将编译产出的 `recovery.cpio.lz4` 与你本机原厂 `vendor_boot.img`（保留原厂平台 ramdisk 与 DTB）重打包为可刷入的 128 MiB `vendor_boot.img`
- `build.sh` / `continue.sh` / `port.py` / `roundtrip.py` / `live_build.py`：本地 WSL 编译与离线布局校验脚本
- `.github/workflows/build-release.yml`：GitHub Actions 自动编译并发布到 Releases

## GitHub Actions 自动编译发布

每次推送代码到 `main` 分支（或手动触发 `workflow_dispatch`），GitHub Actions 会自动：
1. 同步 `twrp-12.1` 清单及 OrangeFox `fox_12.1` 源码并应用所有 PD2339 补丁；
2. 编译 `adbd` 与 `vendorbootimage`；
3. 自动创建 GitHub Release 并上传 `OrangeFox-R12.0-Alpha-PD2339.zip`、`OrangeFox-R12.0-Alpha-PD2339.img`、`PD2339-OrangeFox-recovery.cpio.lz4` 和 `SHA256SUMS.txt`。

> 可选：如果在仓库 **Settings → Secrets and variables → Actions** 中添加名为 `STOCK_VENDOR_BOOT_URL` 的 Secret（指向你本机对应版本的原厂 `vendor_boot.img` 下载直链），CI 还会自动调用 `scripts/repack_vendor_boot.py` 合并原厂平台片段和 DTB，直接发布开箱即刷的 `PD2339-OrangeFox-vendor_boot.img`。

## 本地重打包方法（保留原厂平台内核模块）

PD2339 使用 `vendor_boot` v4 双片段结构（片段 0 为原厂内核模块 `platform`，片段 1 为 `recovery`）。刷机前建议先备份当前槽位 `vendor_boot`，再合并本仓库 Release 中的 `PD2339-OrangeFox-recovery.cpio.lz4`：

```bash
python3 scripts/repack_vendor_boot.py \
  --stock-vendor-boot stock_vendor_boot_a.img \
  --recovery-fragment PD2339-OrangeFox-recovery.cpio.lz4 \
  --mkbootimg path/to/mkbootimg.py \
  --avbtool path/to/avbtool \
  --key path/to/testkey_rsa4096.pem \
  --output PD2339-OrangeFox-vendor_boot.img
```
