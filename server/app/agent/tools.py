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
            "description": "按订单号查询订单状态与明细",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_no": {
                        "type": "string",
                        "description": "订单号",
                    }
                },
                "required": ["order_no"],
            },
        },
    },
]
