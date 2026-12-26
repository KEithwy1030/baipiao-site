# 免费雷达监控 skill

让你的 agent 定期监控 https://mianfeileida.com 的免费试用、限时免费与免费额度,
有符合主人偏好的新机会就提醒。接口说明:https://mianfeileida.com/agents.html

## 触发与频率
- 每天 2 次(早晚各一)足够;本站每天早晚更新,更高频没有新数据。
- 礼貌抓取:单次只拉需要的接口,不要并发刷全量;带正常 User-Agent。

## 步骤
1. 拉 `https://mianfeileida.com/api/today.json` 与
   `https://mianfeileida.com/api/expiring.json`。
2. 比对返回的 `version`/`checksum` 与上次记录;相同则结束,不打扰主人。
3. 新条目按主人偏好筛选(category、needs_card、value_amount、关键词),
   用 `id` 去重,同一条只提醒一次。
4. 提醒内容:标题、value_text、how、needs_card、deadline/deadline_label、
   source_url。48 小时内到期(expiring_48h=true)优先。
5. 领取前提醒主人核对官网;不替主人注册、绑卡、付费。

## 接口
- 今日新增 /api/today.json · 48 小时内到期 /api/expiring.json
- 近 7 天 /api/recent.json · 全量精简 /api/opportunities-lite.json
- 全量 /api/opportunities.json · 分类 /api/category/<slug>.json
- 索引与字段说明 /api/index.json
