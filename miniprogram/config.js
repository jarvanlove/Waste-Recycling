const config = {
  BASE_URL: "http://localhost:8000",
  MOCK_LOGIN: true,
  // 站点信息（V1 客户端常量；后续"设置"模块下沉到服务端）
  SITE: {
    name: "青山回收站",
    addr: "青山区 建设一路 128 号",
    hours: "周一至周日 8:30–19:30",
  },
  // 上门预约时段（V1 不校验时段是否已过）
  SLOTS: ["今天上午 9:00–12:00", "今天下午 14:00–17:00", "今天晚上 18:00–20:00"],
};

module.exports = config;
