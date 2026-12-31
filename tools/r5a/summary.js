function showRecord() {
  const data=D.development[ui.split], cols=D.channels.map(ch=>data.channels[ch]);
  const e=data.equal.values, dir=data.equal.direction, mid=data.interval.D;
  const both=["RCR","template","R","delay","split","inertia","free","continuous","reset"];
  el("result").textContent=`合同 RCR 的等权误差为 ${pct(e.RCR.E)}，低于纯电阻的 ${pct(e.R.E)}，高于模板的 ${pct(e.template.E)}。模型跟上了部分变化，但整体没有胜过模板。`;
  const s=data.split;
  el("meta").textContent=`${s.beats} 个完整搏 · 训练 ${s.train} 搏 · 测试 ${s.test} 搏 · 训练中位周期 ${1000*s.training_period_s} ms · 数据来自暂停前存档`;
  el("recordScores").innerHTML=table(["模型","column 3 · E","column 4 · E","等权 E","全十次 E","直流 E","S<sub>T</sub>","S<sub>c</sub>","S<sub>Δ</sub>"],
    both.map(m=>[names[m],...cols.map(c=>pct(c.scores[m].E)),pct(e[m].E),pct(e[m].E_all10),pct(e[m].E_DC),
      skill(e[m].S_T),skill(e[m].S_c),skill(e[m].S_delta)]),0);
  el("criterion").textContent=`工程判据 D = ${fmt(dir.D,5)}。30 搏配对移动块重抽样 999 次，D 的 2.5% 至 97.5% 分位范围为 [${fmt(mid.q025,5)}, ${fmt(mid.q975,5)}]。它反映这条记录内部的波动，不能代替跨动物结论。`;
  el("discrepancy").textContent=`误差分解解释了两种结果为何并存。合同模型的逐搏中心化误差为 ${pct(e.RCR.center_error)}，低于模板的 ${pct(e.template.center_error)}。但共同搏形误差为 ${pct(e.RCR.common_error)}，大于模板的 ${pct(e.template.common_error)}。各列平方分解后分别取均值。`;
  el("band").innerHTML=table(["通道","训练保留 k","训练流量能量","测试流量能量","S<sub>c</sub>","分块错配 S<sub>c</sub> 第 95 百分位","S<sub>Δ</sub>"],
    cols.map((c,i)=>[D.channels[i],c.harmonics.filter(h=>h.keep).map(h=>h.k).join(" · "),
      per(c.training_energy,3),per(c.scores.RCR.retained_test_fraction,3),skill(c.scores.RCR.S_c),skill(c.block_q95),skill(c.scores.RCR.S_delta)]));
  const k10=cols[0].harmonics.at(-1);
  el("marks").textContent=`两列第十谐波 ${fmt(k10.frequency_hz)} Hz 的训练压力功率占比为 ${per(k10.p_fraction,5)}，低于固定下限 0.01%。全十次评分保留该项，两列的模板比较结论不变。`;
  const titles={template:"固定模板",RCR:"合同 RCR",anchor_RCR:"训练截距 + 合同 RCR",
    anchor_scalar:"训练截距 + 即时标量",anchor_free:"训练截距 + 自由增益",duration:"仅用两搏时长",rotate_template:"只旋转模板"};
  el("post").innerHTML=table(["事后谐波比较","column 3 · E","column 4 · E","等权 E"],Object.entries(titles).map(
    ([m,name])=>[name,...cols.map(c=>pct(c.anchored[m])),pct(data.anchored[m])]));
  el("postText").textContent="训练截距能降低误差，却不改变中心化和相邻差技能。即时标量也能改善，不能把改善独归于 RCR 的跨搏记忆。";
}
const failureText={no_power:"压力没有交流功率",no_retained:"训练后无共同谐波",units:"文件单位错误",interval:"相邻标记间隔异常",
  missing_column:"缺少一列流量",denominator:"测试目标能量为零",optimizer_injected:"模拟所有起点失败",polluted:"预测锁被改动"};
function showMethod() {
  el("failures").innerHTML=table(["注入的错误","返回状态","结果","拒绝原因"],Object.entries(D.failures).map(
    ([k,r])=>[failureText[k],r.status,"不可评估",r.reason]));
  el("status").innerHTML=table(["检查","状态","范围"],[
    ["R3 预设门槛","4 / 4","论文概括口径 3 / 4，表 IV 原始时间戳 45 / 96"],
    ["R3 外部独立签字","PENDING","同作者的独立算法不能代替签字"],
    ["R4 数值检查","PASS","按原报告保留"],
    ["R4 人工复核","PENDING","左右、连接、端点和遗漏分支"],
    ["旧 G_PAIRS","FAIL","4 对既有冲突"],
    ["合并主线 validation","ERROR","17032bc 的 Campaign 初始化失败，9 项未运行"],
    ["716 记录访问","PAUSED","许可待澄清，保留暂停前不可还原汇总"],
    ["确认研究","未开放","候选协议待审，5 只动物继续封存"]]);
  el("provenance").textContent=`候选协议提交 ${D.plan}。配置 SHA-256 为 ${D.sha}。实验台只内嵌公开合成夹具和开发汇总。此页导出故障示例，其他页按当前选择导出相应指标。`;
}
