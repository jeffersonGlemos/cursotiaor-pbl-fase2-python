-- Sequences para IDs
CREATE SEQUENCE alertas_npk_seq START WITH 1 INCREMENT BY 1;
CREATE SEQUENCE aplicacoes_fertilizante_seq START WITH 1 INCREMENT BY 1;
CREATE SEQUENCE missoes_drone_seq START WITH 1 INCREMENT BY 1;
CREATE SEQUENCE producao_soja_seq START WITH 1 INCREMENT BY 1;
CREATE SEQUENCE historico_pivo_seq START WITH 1 INCREMENT BY 1;

-- Tabela de histórico de sensores por pivô (Fase 1 — integração backend↔Oracle)
-- Fonte: snapshot periódico do endpoint GET /api/pivots do Elysia.
CREATE TABLE historico_pivo (
    id NUMBER DEFAULT historico_pivo_seq.NEXTVAL PRIMARY KEY,
    id_pivo VARCHAR2(30) NOT NULL,
    umidade NUMBER(5,2),
    temperatura NUMBER(5,2),
    ph NUMBER(5,2),
    n NUMBER(1),
    p NUMBER(1),
    k NUMBER(1),
    estado_bomba VARCHAR2(3),
    capturado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_historico_pivo_pivot_time ON historico_pivo(id_pivo, capturado_em DESC);

-- Tabela de produção de soja (Tarefa 3 — fonte única para análise R)
-- Variáveis: ano (quant. discreta), producao_mil_ton (quant. contínua),
--            produtividade_kg_ha (quant. contínua), estado/regiao (qual. nominal),
--            categoria_produtividade (qual. ordinal)
CREATE TABLE producao_soja (
    id NUMBER DEFAULT producao_soja_seq.NEXTVAL PRIMARY KEY,
    ano NUMBER(4) NOT NULL,
    estado VARCHAR2(2) NOT NULL,
    regiao VARCHAR2(20) NOT NULL,
    producao_mil_ton NUMBER(12,2) NOT NULL,
    produtividade_kg_ha NUMBER(8,2) NOT NULL,
    categoria_produtividade VARCHAR2(20) NOT NULL
        CHECK (categoria_produtividade IN ('Baixa','Média','Alta','Muito Alta')),
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tabela de alertas NPK/pH
CREATE TABLE alertas_npk (
    id NUMBER DEFAULT alertas_npk_seq.NEXTVAL PRIMARY KEY,
    zona VARCHAR2(10) NOT NULL,
    momento_alerta TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    nivel_n NUMBER(10,2),
    nivel_p NUMBER(10,2),
    nivel_k NUMBER(10,2),
    nivel_ph NUMBER(5,2),
    tipo_deficiencia VARCHAR2(50) NOT NULL,
    status VARCHAR2(20) DEFAULT 'PENDENTE' CHECK (status IN ('PENDENTE', 'DRONE_DESPACHADO', 'RESOLVIDO'))
);

-- Tabela de missões de drone (referenciada por aplicacoes_fertilizante)
CREATE TABLE missoes_drone (
    id NUMBER DEFAULT missoes_drone_seq.NEXTVAL PRIMARY KEY,
    id_alerta NUMBER REFERENCES alertas_npk(id),
    zona VARCHAR2(10) NOT NULL,
    status VARCHAR2(20) DEFAULT 'PARADO' CHECK (status IN ('PARADO','DESPACHADO','DECOLANDO','VOANDO','ENTREGANDO','RETORNANDO','POUSANDO','POUSADO')),
    despachado_em TIMESTAMP,
    concluido_em TIMESTAMP,
    cargo VARCHAR2(100),
    log_telemetria CLOB
);

-- Tabela de aplicações de fertilizante (FK para missoes_drone fecha o loop
-- alerta→missão→aplicação para rastreabilidade completa)
CREATE TABLE aplicacoes_fertilizante (
    id NUMBER DEFAULT aplicacoes_fertilizante_seq.NEXTVAL PRIMARY KEY,
    zona VARCHAR2(10) NOT NULL,
    id_alerta NUMBER REFERENCES alertas_npk(id),
    id_missao NUMBER REFERENCES missoes_drone(id),
    momento_aplicacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    produto VARCHAR2(100) NOT NULL,
    quantidade_kg NUMBER(10,2) NOT NULL,
    aplicado_por VARCHAR2(50) DEFAULT 'DRONE'
);
