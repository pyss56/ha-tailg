# TAILG Smart for Home Assistant

一个面向台铃智能 App 3.5.9 的非官方 Home Assistant 自定义集成。已在优骏 2025 超能 CE 版 KS 上确认云端会返回：在线状态、电量、预计续航、电池电压及 GPS 上报时间。

> 这是基于 App 公开安装包中发现的未文档化接口构建的诊断预览版。台铃可以随时变更云端接口或令牌机制。

## HACS 安装

1. 将此目录初始化为一个 Git 仓库并推送到你自己的 GitHub 私有或公开仓库。
2. HACS → 右上角菜单 → **自定义仓库**，填入仓库地址，类别选择 **Integration**。
3. 安装 `TAILG Smart`，重启 Home Assistant。
4. 设置 → 设备与服务 → 添加集成 → 搜索 `TAILG Smart`。

HACS 要求仓库根目录包含 `hacs.json`，组件放在 `custom_components/tailg/`；本目录已经符合该结构。[HACS 集成仓库规范](https://hacs.xyz/docs/publish/integration/)

## 配置方式

在 Home Assistant 的集成配置页有两种登录方式：

- 已有官方 App 的 `Authorization`：直接填写并验证，不发送短信，也不需要验证码。
- 没有 Authorization：填写台铃智能 App 的注册手机号，点击下一步请求短信验证码；输入短信码后，组件会自动获取并保存 Authorization。

短信码只用于当前登录步骤，不会写入 Home Assistant。登录会话会保存在 HA 的配置条目中（与其他云端集成的令牌相同），请勿贴到 GitHub、Issue、截图或聊天中。

官方 App 自 3.5.9 起在发送短信前加入了腾讯滑块验证：滑块通过后先调用 `app/captcha/slider/verify` 换取一次性的 `captchaPassToken`，再把它交给 `app/sms/loginCode`。0.2.8 起集成内置了滑块辅助页面：

1. 在浏览器打开 `http://<你的 Home Assistant 地址>/api/tailg/static/tailg-captcha.html`；
2. 拖动滑块完成官方验证，页面会生成形如 `ticket|randstr` 的「验证结果」，点击复制；
3. 回到 HA 的 TAILG Smart 配置页面，把它粘贴到「人机验证结果」一栏并提交；
4. 集成会自动调用滑块校验接口换取 `captchaPassToken`，然后请求短信验证码，按提示输入短信码完成登录。

该结果约 5 分钟有效且只能使用一次；若提示失效，重新打开滑块页面再验证一次即可。如果你已经通过抓包拿到了 `captchaPassToken`，也可以直接把它粘贴到同一栏，集成会原样使用。滑块由你本人在浏览器中完成，集成不绕过任何验证。

## 实体与远程控制

除在线、电量、预计续航、电压和车辆位置外，组件还会读取云端的当月最新行程里程与时长、本月骑行总里程（附按日摘要与单次行程）以及 GPS 上报时间。App 的行程接口以“米”和“秒”返回数据，组件会转换为公里和中文时长。`maxMileage` 在这台车上与“预计续航”相同，并不是累计里程，因此组件不再将它错误显示为累计/最大里程；升级到 0.2.3 后，旧的错误实体会自动删除。若台铃云端没有返回有效坐标，HA 会显示车辆位置不可用；这不是定位被推测或伪造。

0.3.0 起新增三个二进制传感器（`binary_sensor`）：**通电状态**（云端 `acc`）、**防盗设防**（`defenceStatus`）和**车辆在线**。台铃云端的 `online` 字段滞后严重——车已熄火掉线后它仍长时间返回 `true`，而控制接口会拒绝「当前车辆不在线」。因此「车辆在线」和「车辆状态」传感器改为按车端实际活跃度判断：`acc == 1`，或 GPS 上报时间在 5 分钟以内（车在线时约每分钟上报一次），并保留原始云端值在属性 `cloud_online` 中；属性还附带 `acc`、`gps_age_minutes` 方便排查。

## 骑行历史图表卡

组件内置一个无外部依赖的 Lovelace 图表卡，以日为单位展示本月骑行距离，并列出最近五天的距离、时长和次数。0.2.4 同时增加“车辆纬度”和“车辆经度”实体；车辆位置地图使用这两个云端原始坐标。

1. 设置 → 仪表盘 → 右上角三点 → **资源** → 添加资源：`/api/tailg/static/tailg-history-card.js`，类型选择 **JavaScript 模块**。
2. 新建或编辑仪表盘卡片，选择手动卡片并填入以下内容（将实体 ID 改成你的实际实体 ID）：

```yaml
type: custom:tailg-history-card
entity: sensor.tailg_smart_this_months_riding_distance
title: 台铃骑行历史
days: 14
```

资源只需要添加一次；升级后刷新浏览器页面即可载入新版图表。

## 远程控制面板卡片

组件还内置一个车辆总览 + 远程控制卡片，自动发现台铃实体（电量、续航、电压、本月骑行、最近行程、通电、设防、在线、GPS 上报）和六个控制按钮，外观参照台铃 App 与社区卡片，直接在仪表盘里操作，无需配置实体 ID。

1. 设置 → 仪表盘 → 右上角三点 → **资源** → 添加资源：`/api/tailg/static/tailg-control-card.js`，类型选择 **JavaScript 模块**（骑行历史卡片对应 `/api/tailg/static/tailg-history-card.js`）。
2. 在仪表盘添加卡片，选择手动卡片并填入：

```yaml
type: custom:tailg-control-card
title: 台铃远程控制
# 多辆车时可指定 device_id 只显示某一辆
```

卡片会调用 `button.press` 服务，点击后显示命令是否被云端受理；只在按下按钮时发送指令。

### 定位与踪迹

车辆位置实体 `device_tracker.*` 同时提供了经纬度，可直接挂到高德地图卡片（`custom:amap-map-card`）上，并开启 `history: true` 查看历史轨迹回放：

```yaml
type: custom:amap-map-card
center: [31.812, 121.672]
zoom: 14
height: 380px
history: true
entities:
  - entity: device_tracker.you_jun_2025ebchao_neng_kq12eban_zs_a
    name: 台铃
```

在「地图」仪表盘或独立「台铃」页里添加上面的实体即可显示定位，点击地图上的轨迹按钮可查看 recorder 中的历史足迹。

集成包含远程锁车、解锁、启动、停止、寻车和开座桶按钮。0.2.9 起这些按钮**默认启用**，可直接在设备页面使用；不想用的按钮仍可在实体设置中单独禁用。每次按下都会向台铃云端发送真实车辆指令，因此只应在确认车辆状态和周边安全后使用。轮询、刷新和重启不会触发任何控制。

注意：

- 如果车辆当前没有连接到台铃云端（休眠、断电或信号弱），按按钮会收到云端返回的「当前车辆不在线，请等待重连后再试」，等车辆在线后再试即可。
- 在实体设置里启用/禁用按钮属于实体注册表变更，Home Assistant 会延迟约 30 秒再重载集成；这段等待期内该实体短暂显示为「不可用」，重载完成后自动恢复为「未知」（按钮按下前没有状态，属正常）。

完整的按日历史轨迹接口还需官方 App 请求中的用户标识字段；当前版本先提供官方的当月最新行程摘要。

## 已确认的 App 接口

- 基础地址：`https://www.tailgdd.com/v1/api/`
- 活跃车辆状态：`POST app/centralControl/carStatus`
- 请求头：`Authorization`、`Forward-Service-Ip: localhost`、`language: zh_CN`、`User-Agent: okhttp/4.9.3`
- 请求体：`{"phoneMode": "..."}`

以上内容来自你手机上已安装的台铃智能 3.5.9（build 1077）APK；不包含账户或车辆私有数据。

## 开发状态

已验证 CE 版 KS 的字段映射：`online`、`electricQuantity`、`mileage`、`maxMileage`、`voltage` 与 `gpsReportTime`。组件绝不会将云端响应中的 MQTT 凭据、IMEI、ICCID 或口令字段暴露为 HA 属性；IMEI 仅在内存中用于你主动按下远程控制按钮时的官方请求。位置实体仅呈现车辆云端已返回的坐标。

## 常见问题

### 配置时提示“无法完成认证或获取车辆状态”

台铃云端前面的 CloudWAF 会拦截 `User-Agent` 以 `Python/` 开头的请求，返回 HTTP 418 和一段 HTML“访问被拦截！”页面；而 Home Assistant 的 aiohttp 默认就使用 `Python/3.x aiohttp/...`，导致请求解析失败并显示该提示。0.2.5 起已显式发送 `User-Agent: okhttp/4.9.3` 绕过此拦截；若仍失败，请查看 HA 日志中 `tailg` 相关报错，并确认 HA 主机能访问 `https://www.tailgdd.com`。

### 图标不显示

0.2.6 起组件内置 `brand/icon.png` 与 `brand/icon@2x.png`。若 Web 界面仍显示默认图标，请强制刷新浏览器缓存（Ctrl+F5）或重启 Home Assistant。
