Avery OS v81 验收要点
=====================
镜像：openAveryOS-24.04-v81.qcow2（2.8G，qemu-img check 通过）
ISO ：openAveryOS-24.04-live.iso（2.5G，QEMU 从 ISO 冷启动实测进桌面，壁纸/图标/胶囊/时钟正常）
默认：无密码自动登录，开机先显示锁屏页约 4 秒后进桌面；设密码后走 lightdm 登录界面

本版新增
--------
1. 控制中心（胶囊第 3 个按钮 / Ctrl+Alt+C）：免打扰、位置信息、飞行模式、无线投屏、省电、
   护眼、深色、录音机、计时器、计算器、速记、录屏、键鼠共享、截屏、区域截屏、个人热点
   - 图标 18 张全部自绘（原创几何图形，48/96px 双语料，无第三方素材）
   - 能平替的一律直达系统自带开源软件：xcalc / mousepad / audacity / xfce4-screenshooter / ffmpeg / nmcli / rfkill
2. 系统优化：内核参数（swappiness、dirty、inotify、BBR、TCP Fast Open）、字体渲染
   （hintslight + rgb 次像素 + Noto Sans CJK 优先）、默认软件（mimeapps：Firefox/VLC/Ristretto/
   Mousepad/Evince）、渲染（modesetting + TearFree，合成器开关收敛）
3. 桌面图标去重：改为系统级 xfconf 默认关掉 xfdesktop 自带的主目录/文件系统/回收站，
   只保留 Avery 自己放的四个快捷方式（实测桌面各一份）
4. 锁屏恢复壁纸后台化 + trap 清理锁标记：开机不再出现"停在纯色桌面"和 rc=124 超时

已知限制
--------
- 验证机是纯软件模拟（TCG，2 vCPU），GTK 应用首帧需要 60-90 秒；真机为秒级
- 无线投屏 / 键鼠共享：本版为入口 + 检测，未接 Miracast 与局域网配对协议
