# ADR-01: Modular Monolith

- **Status:** Accepted
- **Context:** A small marketing engineering team needs strong transactional guarantees across domains (e.g., campaign launch touches campaigns, segments, audience snapshots, and message queuing).
- **Decision:** Build a modular monolith with strict feature-module boundaries (`router -> service -> repository -> models`) and an internal domain event bus.
- **Alternatives Considered:** Microservices with distributed sagas.
- **Consequences:** Less independent deployment scaling per module, but far simpler ACID transactions, local debugging, and zero network overhead between modules.
