# C4: containers

```mermaid
flowchart TB
    medico["Médico interessado"] --> fe
    equipe["Equipe da operação"] --> fe
    escritorio["Escritório parceiro"] --> fe
    subgraph sistema["MedPrev (nome interno)"]
        fe["Frontend Next.js 16<br/>público + /painel"] --> api["API Django 6.1 + DRF"]
        api --> pg[("PostgreSQL 18")]
        api --> mq[["RabbitMQ"]]
        api --> rd[("Redis")]
        api --> s3[("Object Storage")]
        wk["Workers Celery"] --> pg
        wk --> mq
        wk --> s3
    end
    wk --> wa["WhatsApp Cloud API"]
    wa -. webhook .-> api
    wk --> em["E-mail transacional"]
    wk --> fp["Fontes públicas (CNES, Receita)"]
```
