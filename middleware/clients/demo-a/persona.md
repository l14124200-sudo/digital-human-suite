# 演示客户 A · 人设占位说明

- 客户 ID：demo-a
- 用途：演示客户 A 的主播人设文件占位。正式人设沿用已交付卖货版人设的结构与铁律
  （参考 `~/workspace/xiaoya-douyin/personas/xiaoya.json`：只讲产品资料、不编造、
  不说绝对化用语、被问起如实承认是 AI 数字人、买东西只走直播间购物车）。
- 落位方式（二选一，正式部署时定）：
  1. 把按本客户改好的人设 JSON 放进桥接代码的 `personas/` 目录，文件名与
     本目录 config.json 里 `llm.persona` 的值一致（当前占位值：`demo-a`）；
  2. 或把人设全文粘进 config.json 的 `llm.system_prompt` 兜底字段。
- 内容要求：人设里引用的产品信息必须与同目录 `product.json` 一致；
  价格、卖点以 product.json 为唯一口径，人设里不另写一套数字。
- 本文件只是占位说明，不含任何真实人设全文与密钥。
