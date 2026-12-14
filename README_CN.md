# phosphene-audit

这个离线工具回答两个问题。编码器给出的幅度、频率、脉宽是否满足声明的数值预算？如果还有明确的脉冲相位与时钟，逐时刻和滑窗预算是否成立？

v1.0.0 的范围为 `GO_SCOPED`。工具不连接设备，不控制刺激，不提供模型排名。

## 从 41 个并列项开始

```sh
python -m pip install .
python -m phosphene_audit demo --case lee-tie
phosphene-audit replay --witness demo-lee-tie/witness.json
```

容量是 40。如果把第 40 大的幅度当门槛，并保留所有等于门槛的通道，就可能留下 41 个。示例通过预先确定的顺序裁去 1 个。修复命令返回 0，随后重放原始失败会返回 1。两者都符合预期。

```sh
python -m pip install ".[p2p]"
phosphene-audit demo --case shared-return
```

两份构造刺激的总绝对电流峰值均为 200 µA。在声明的理想共同回流下，同极性峰值为 200，反极性为 0。前者违反合成限额，命令返回 1。缺少可选依赖时返回 2。输入损坏等错误返回 3。

## 看报告时先分清分母

独立冒烟集有 16 段视频、256 帧、512 条编码记录。原始报告中的 119 条目标记录里，99 条只需纠正浮点判决，20 条实际改变了幅度。修复后仍有 109 条精确判据失败，其中 15 条原先漏报。详情见[证据表](EVIDENCE.md)。

每次运行请使用新目录，已有证据不会被覆盖。目录内重放会从原始输入重建见证并核对完整包。单独重放只能证明见证自身能复现。比较默认要求原始输入摘要和配置均一致，异源比较需显式使用 `--mode independent`。记录标识请用匿名编号。见证及比较包含可复算的数值，仍需按数据权限保存。

[公开重建](REPRODUCIBILITY.md#public-independent-rebuild)仅使用自行取得的 Lee 和 DAVIS 材料，复算 640 条编码记录及配对回流对照。历史验真还需要私有冻结目录，核对其中的 137 份见证与 1,001 条事件记录。

- [输入、判据与七种调用方式](AUDIT_CONTRACT.md)
- [复现步骤](REPRODUCIBILITY.md)和[上游归属](UPSTREAM_ATTRIBUTION.md)
- [科学边界](SCIENTIFIC_LIMITATIONS.md)和[大一直觉讲义](STUDY_GUIDE_CN.md)
- [版本记录](CHANGELOG.md)

本项目实际代码由 AI 完成，全部测试与公开证据复核均已在本地实跑验证。
