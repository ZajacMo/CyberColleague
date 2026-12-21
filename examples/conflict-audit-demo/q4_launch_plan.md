# Q4 AI Customer Support Pilot — Launch Plan (`q4_launch_plan.md`)

## 1. Objective
Launch the Q4 bilingual AI Customer Support Pilot across web and mobile help centers by **November 15**, handling tier-1 order status, refund policy, and invoice FAQ tickets while escalating complex billing disputes to human agents.

## 2. Hard Launch Gates (Non-Negotiable)
- **Hard Budget Cap**: Total Q4 cloud inference and hosting spend **must not exceed CNY 120,000** (`<= 120,000 元`). Any spend above this cap requires a VP Finance budget waiver before contract signature.
- **Latency Redline**: Under peak promotional traffic (180 concurrent sessions), end-to-end first-answer latency **must satisfy `p95 <= 800 ms`**. Anything slower than `800 ms` triggers user chat abandonment above 14%.

## 3. Deliverable Required for Sign-Off
Produce a verified **Cost & Latency Sign-Off Audit (`q4_cost_latency_audit.md`)** comparing all vendor quote tiers against both launch gates, flagging any contradiction, and locking in one recommended deployment baseline.
