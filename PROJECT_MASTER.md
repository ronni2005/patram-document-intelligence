# PATRAM 1.5 — Read, Then Retrieve

## 1. Project Objective

Build an experimentally evaluated document intelligence and retrieval system using **BharatGen Patram 1.5**.

The system should process information from multiple documents, retrieve relevant evidence, answer user questions with accurate page-level citations, and explicitly abstain when the answer cannot be found.

The goal is not simply to build a working RAG application. The goal is to investigate and demonstrate which document-processing and retrieval strategies work best.

## 2. Competition

- **Competition:** BharatGen Hackathon 2026
- **Track:** Track 2 — PATRAM 1.5
- **Theme:** Read, then retrieve
- **Submission deadline:** December 28, 2026, 11:59 PM
- **Participation:** Individual

## 3. Core Research Questions

1. How should Patram 1.5 outputs be represented for retrieval?
2. Which chunking strategies work best for document collections?
3. How should we retrieve information from tables, charts, and structured content?
4. Does page-level or element-level processing improve retrieval?
5. Can the system answer Indian-language questions over English documents?
6. How reliably can the system cite source pages?
7. Can it correctly identify when information is absent?

## 4. Technical Constraints

- Use Patram 1.5 open weights.
- Prefer free tools and compute.
- Use Google Colab or another free cloud environment for model inference, subject to availability.
- Local development environment: Windows, Python, VS Code.
- Local hardware is not suitable for full Patram 1.5 inference.
- Avoid unnecessary dependencies and infrastructure.
- Keep experiments reproducible.

## 5. Evaluation Philosophy

Every important design decision should be supported by experiments.

We should:
- Establish a baseline.
- Compare meaningful alternative approaches.
- Use a fixed evaluation dataset.
- Measure retrieval and answer quality separately.
- Evaluate citation correctness and abstention.
- Record configurations, metrics, observations, and limitations.
- Compare against at least one alternative document-reading approach.

Never claim an approach is better without experimental evidence.

## 6. Working Principles

- Understand the problem before implementing a solution.
- Discuss architecture and alternatives before finalizing decisions.
- Implement in small, testable increments.
- Prefer measurable improvements over unnecessary complexity.
- Keep the implementation explainable and reproducible.
- Do not silently change agreed architecture.
- Document important decisions and their rationale.

## 7. Collaboration

- ChatGPT: research, architecture, experiment design, technical explanations, and review.
- Claude Project: implementation assistance and code review.
- User: project ownership, technical decisions, execution, testing, and validation.
- GitHub: source control and canonical project documentation.
- VS Code: local development.
- Google Colab: cloud inference and experiments requiring additional compute.

## 8. Submission Deliverables

- Public GitHub repository.
- Working document question-answering system.
- Source-page citations.
- Evaluation on relevant public benchmarks and/or a documented custom dataset.
- Comparison with at least one alternative document-reading approach.
- Demo video (maximum 3 minutes).
- Technical write-up (maximum 2 pages).
