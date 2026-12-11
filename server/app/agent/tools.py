TOOL_SPECS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "get_today_prices",
            "description": "查询今日某一回收品类的最新报价",
            "parameters": {
                "type": "object",
                "properties": {
                    "category_name": {
                        "type": "string",
                        "description": "回收品类名称，如 纸板、废铁",
                    }
                },
                "required": ["category_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "查询当前登录居民本人的回收订单进度或结算金额；不传 order_no 时返回最近最多 3 单",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_no": {
                        "type": "string",
                        "description": "订单号，如 R20261209-4820；纯数字可传订单尾号或数字 id",
                    },
                    "status": {
                        "type": "string",
                        "enum": ["pending", "accepted", "done", "cancelled"],
                        "description": "可选状态筛选，仅在未提供 order_no 时生效",
                    },
                    "latest_settled": {
                        "type": "boolean",
                        "description": "问「上次结算多少钱」时传 true：按结算时间查最近一笔已结算订单",
                    },
                },
                # 全部参数可选；省略 required 键以兼容严格校验空 required 数组的供应商
            },
        },
    },
]
