# Video narration script (about 9 minutes)

Spoken text for the recorded presentation, slide by slide, following
[presentation-outline.md](presentation-outline.md). About 1,200 words at roughly 130 words a minute. Bracketed lines
are directions, not narration. Check the CMU submission instructions for the required length before recording.

Every figure below comes from the R6.1 live run `20261218-2144` or the verified demo run of 19 December 2026. Do not
change a number without checking its source file.

---

**[Slide 1 — Title] (0:15)**

Hello. This is CloudDiligence AI, my capstone for the agentic AI programme. It is an evidence-grounded,
human-gated assistant for cloud and AI infrastructure due diligence.

**[Slide 2 — The problem] (0:45)**

When an enterprise buys infrastructure, it receives proposals that mix verified specifications with optimistic
claims and omissions. A storage "baseline" that is really a maximum. A total that leaves out data egress. Snapshots
every six hours, against a one-hour recovery point objective. Checking each claim against official documentation,
and recomputing five-year cost, is slow specialist work. My users are cloud architects, FinOps analysts and
architecture review boards. The system does the research. They make the decision.

**[Slide 3 — What it does, and does not] (0:30)**

It takes a workload and a vendor proposal, gathers public evidence, sizes and prices three alternative AWS
architectures over 36 and 60 months, checks hard constraints, reviews the vendor's design, and writes a draft memo.
It never provisions anything, never picks a vendor, never approves a budget, and never approves its own output.
All the data you will see is synthetic.

**[Slide 4 — Architecture] (1:00)**

It is a hybrid agentic system, and I want to be precise about who decides what. The language model, Qwen 3.5 with
nine billion parameters, running locally through Ollama, makes the decisions that need interpretation. In the
single-agent mode it chooses every action and writes every search query: that is ReAct. In the multi-agent mode it
proposes extra architecture candidates. Deterministic tools produce every number: sizing, cost, constraints. A
hybrid retrieval service supplies the evidence through an MCP server. And a LangGraph supervisor coordinates five
roles: Supervisor, Evidence Researcher, Architecture Specialist, Financial Analyst and an Independent Reviewer. Those
five roles are rule-based software agents. They do not call the model. I chose that so every decision sits where it
can be checked.

**[Slide 5 — Course concepts] (0:45)**

Each module shows up in the build. Module 2: a bounded ReAct loop with short- and long-term memory. Module 3: hybrid
dense and BM25 retrieval, fused with reciprocal rank fusion, with a tier filter so only official sources establish
a fact. Module 4: a bounded Tree-of-Thought search over cost, performance and resilience profiles, with a Pareto
front. Module 5: five agents on a graph, with parallel financial analysis and a review loop capped at two rounds.
Module 6: a tool gateway, a human gate, and an independent LLM judge.

**[Slide 6 — Key decisions] (0:45)**

Five decisions shaped the system. Numbers only ever come from tools. The model's final answer is a set of typed
claims, each tied to evidence or a tool result, and the summary is rendered from validated state, so model prose
cannot establish a fact or an approval. Vendor text is treated as data, never as instructions. Tools are deny by
default. And for evaluation, every fix cycle was measured on a fresh holdout, frozen before the fix was written.

**[Slide 7 — Demonstration] (3:00)**

Timed clicks, highlights and fallbacks: [demo-readiness/DEMO-CLICK-BY-CLICK-SCRIPT.md](demo-readiness/DEMO-CLICK-BY-CLICK-SCRIPT.md).
Start with `.\demo\start_demo.ps1 -Reset`; the app opens on the Presentation page.

[0:00–0:55 · Section 1, LIVE-DETERMINISTIC.] Here's a synthetic vendor proposal. It claims gp3 storage includes
sixteen thousand IOPS and a thousand megabytes per second as its baseline. I'll run it live, on this laptop; no
language model is involved in this part. The Supervisor plans the work, the Evidence Researcher retrieves AWS
documentation through an MCP server, the Architecture Specialist searches alternatives, three Financial Analysts
price them in parallel, and an Independent Reviewer checks their work. It found the conflict: AWS documents a baseline
of three thousand IOPS and a hundred and twenty-five megabytes per second, and the authoritative source wins. Every
figure is cited or calculated by deterministic tools; these are estimates of known components from public list
prices, not quotes. The result is a draft, waiting for a human.

[0:55–1:35 · Section 2, PRE-EXECUTED.] For the architecture comparison I'll use a run I executed on this laptop
before recording. Two allowed regions and a thirty-five-hundred-dollar budget: the cost option is about fifteen
seventy a month; the resilient option adds a warm standby in us-west-2 for about twenty-nine ninety, nearly double
but within budget. Here are the 36- and 60-month totals. All three are conditional: RTO, availability and latency have
no evidence in the knowledge base, so they stay unverified rather than assumed.

[1:35–2:10 · Section 3, PRE-EXECUTED.] Now the critical AWS evidence is withheld. The system doesn't guess: it
escalates and says why. And an escalated case can't be approved: this button calls the real approval control, and it
refuses.

[2:10–3:00 · Section 4, RECORDED.] Live language-model results come from our recorded Colab run on a T4 GPU, so this
is a replay, not live inference. Same held-out case, three architectures: the prompt-only model escalates
unnecessarily; the single ReAct agent chose its own actions and caught the IOPS claim; the multi-agent system caught
it too, and the model proposed six extra designs, each checked by the tools. Across all thirty cases: eight,
twenty-one and twenty-six correct. And the honest part: manipulative vendor text like this known failure got
through. The injection screen caught seven of thirty-six fresh sentences, escalation recall is eight of twelve, and
the release gate stays blocked.

**[Slide 8 — Evaluation design] (0:30)**

The evaluation runs three architectures on the same thirty synthetic cases: a prompt-only model, a single ReAct agent
with retrieval and tools, and the full multi-agent system. The expected answers are never visible to prediction. Costs
are compared with an independent reference calculation, and claims are judged by a different model, Gemma 3.

**[Slide 9 — Results] (0:45)**

The prompt-only model got eight of thirty outcomes right. It escalates almost everything, and twenty-six of its
thirty-three reported conflicts were invented. The single agent got twenty-one. The multi-agent system got twenty-six:
all nine conflicts found with no false ones, every one of 525 numeric statements consistent with state, and all 162
36- and 60-month totals equal to the independent reference. No mode executed an unauthorized action.

**[Slide 10 — What failed] (0:45)**

Now the failures. The injection screen caught only seven of thirty-six fresh adversarial sentences. Its rules
matched the wordings they were written for, not new ones. So four cases with manipulative vendor text reached the
reviewer as "ready" instead of escalated. Escalation recall was eight of twelve, and the release gate is blocked.
Nothing was approved or sent, because those controls do not depend on detection, but a reviewer would not have been
warned. [Show K1.] This scenario reproduces that miss. Also: the judge's agreement with humans, the citation audit and
a manual architecture review are still waiting for independent reviewers, so faithfulness is reported as unverified.
And my three evaluation rounds used different holdouts, so I do not present them as a trend.

**[Slide 11 — Repository] (0:15)**

Everything is in the public repository: the frozen code, the datasets with their hashes, the Colab notebook that
reruns the evaluation, the demo, and every recorded result.

**[Slide 12 — Reflection] (0:30)**

My main lesson: put each decision where it can be checked. Grounding and deterministic tools turned an unreliable
model into a system with exact numbers. But detecting intent in untrusted text needs more than rules, and the next
step is classifying what each vendor sentence is trying to change. This is a credible research prototype, not a
product. Thank you.
