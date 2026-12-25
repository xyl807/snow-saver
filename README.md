# snow-saver

GNOME 桌面上的北欧雪夜屏保。空闲两分钟后，每块显示器都会铺开一片雪山和松林。时钟按分钟更新，雪花在树枝和屏幕底部逐渐堆积。移动鼠标或按键即可返回桌面。

![虚拟屏幕实测，雪山与木屋上方显示时间和日期，底部逐渐积雪](preview.png)

> **屏保不提供密码保护。** 安装脚本保留 GNOME 的锁屏、电源和熄屏设置。已锁屏或应用阻止桌面进入空闲时，屏保会让出显示。

## 快速安装

已在 Ubuntu 26.04 的 GNOME Wayland 双屏环境配合 XWayland 和 xsnow 3.8.6 测试。请在登录后的 GNOME 终端中以普通用户运行。需要 Git、systemd 用户服务和 GNOME 的会话总线。

```bash
git clone https://github.com/xyl807/snow-saver.git
cd snow-saver
./install.sh --apt
~/.local/bin/snow-saver
```

最后一行会立即全屏显示雪景，移动鼠标或按键即可退出。若 `~/.local/bin` 已在 PATH 中，可直接使用下列命令。

| 命令 | 行为 |
| --- | --- |
| `snow-saver` | 立即启动，不限时，移动鼠标或按键退出 |
| `snow-saver --preview` | 预览约 8 秒后自动退出，也可用鼠标或键盘提前结束 |
| `snow-saver --help` | 显示用法 |

手动启动不改变自动屏保的等待时间。用户服务仍会在空闲 120 秒后启动屏保。已有屏保显示时，重复运行命令不会叠加窗口。

### 安装选项

| 命令 | 用途 |
| --- | --- |
| `./install.sh --apt` | 通过 sudo 更新 APT 索引并安装依赖，然后安装屏保、启用并重启用户服务 |
| `./install.sh` | 使用现有依赖安装或升级，不调用 sudo |
| `./install.sh --check` | 仅检查图像、字体、Python 库和 xsnow，不启动服务 |
| `./install.sh --no-start` | 只安装文件和启动命令，保留服务原有启用状态 |

系统依赖包括 xsnow、GTK 3、PyGObject、Pillow、python3-xlib、Lato 字体、时区数据和 XWayland。请勿用 sudo 运行整个脚本。仓库不携带 xsnow 可执行文件和运行库。若安装目录已有本地解包的 `pkg/usr/games/xsnow`，会优先使用它，随后依次查找 `/usr/games/xsnow`、`/usr/bin/xsnow` 和 PATH。

## 自定义

默认空闲时间为 **120 秒**，时区为 **Asia/Shanghai**。要改为 5 分钟，请执行 `systemctl --user edit snow-saver.service`，在编辑区写入以下内容。

```ini
[Service]
Environment=SNOW_IDLE_SECONDS=300
Environment=SNOW_TIMEZONE=Asia/Shanghai
```

保存后运行 `systemctl --user restart snow-saver.service`。时区使用 IANA 名称，空闲时间使用正整数秒。直接预览时可运行 `SNOW_TIMEZONE=UTC ~/.local/bin/snow-saver --preview`。

雪景参数集中在 [saver.py](saver.py) 的 `options` 中。分开存放源码和安装目录时，改完源码后重新执行 `./install.sh`。

| xsnow 参数 | 默认值 | 作用 |
| --- | ---: | --- |
| `-snowflakes` | 400 | 降雪量，xsnow 默认值的 4 倍 |
| `-flakecountmax` | 1800 | 每个屏幕的活动雪花数量上限 |
| `-snowspeedfactor` | 135 | 下落速度百分比 |
| `-ssnowdepth` | 300 | 底部积雪厚度上限，单位为像素 |

积雪从每次启动屏保时开始计算。预览时间较短，可运行 `snow-saver` 持续观察积雪。高分辨率多屏环境下，可先降低活动雪花数量以减轻负载。

## 日常管理

```bash
# 查看状态和最近日志
systemctl --user status snow-saver.service
journalctl --user -u snow-saver.service -n 50 --no-pager

# 停用并取消登录自启
systemctl --user disable --now snow-saver.service

# 恢复登录自启并立即运行
systemctl --user enable --now snow-saver.service
```

升级时在源码目录运行 `git pull --ff-only` 和 `./install.sh`。安装文件位于 `~/.local/share/snow-saver/`，用户服务位于 `~/.config/systemd/user/snow-saver.service`。安装脚本替换不同内容的普通文件前，会将旧文件备份到 `~/.local/state/snow-saver/backup.*`。Git 更新源码本身不在此备份范围内。

## 常见问题

- **APT 找不到 xsnow**　检查 Ubuntu 是否启用了 multiverse 软件源，并用 `apt-cache policy xsnow` 查看候选版本。
- **预览正常，空闲后没有显示**　检查服务状态，确认 GNOME 没有先熄屏或锁屏，视频播放和演示软件也可能阻止空闲。可将屏保等待时间设得更短。
- **找不到显示器或会话总线**　在本机 GNOME 图形终端运行，确认 XWayland 可用。其他桌面环境未验证。
- **想彻底移除**　先停用服务，再移除上述用户服务文件和 `~/.local/bin/snow-saver` 链接，执行 `systemctl --user daemon-reload`。检查安装目录中是否有源码、备份或自定义素材，再按需清理。系统依赖可保留供其他应用使用。

## 工作原理

程序通过 GNOME Mutter 获取空闲时间，用 GTK 3 创建全屏窗口，并将 [雪夜背景](fjord.jpg) 和时钟画到 X11 背景图上。每个窗口由一个独立的 [xsnow](https://sourceforge.net/projects/xsnow/) 进程绘制雪花、极光和圣诞老人。时钟刷新只更新局部背景，因此不会清空已有积雪。
