Avery OS v80 验收要点
=====================
镜像：openAveryOS-24.04-v80.qcow2（2.8G，qemu-img check 通过）
ISO ：openAveryOS-24.04-live.iso（2.5G，QEMU 从 ISO 启动实测进入桌面）
默认：无密码自动登录，开机先显示锁屏页 4 秒后进桌面
密码模式：设置 → 安全 里设密码后自动关闭自动登录，开机走 lightdm 登录界面（背景为 Avery 锁屏图）
已知未完成：锁屏页在软件模拟（TCG）验证机上偶尔不显示（xfconf 间歇无响应），真机预期正常，待复核
