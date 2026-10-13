-- primary list of topucs
CREATE TABLE common_core_topics (
    topic_id SERIAL PRIMARY KEY,
    grade VARCHAR(50) NOT NULL,
    topic_name VARCHAR(255) NOT NULL,
    identifier VARCHAR(100) UNIQUE NOT NULL
);
-- topics with descriptions
CREATE TABLE common_core_descriptions (
    description_id SERIAL PRIMARY KEY,
    identifier VARCHAR(100) REFERENCES common_core_topics(identifier) ON DELETE CASCADE,
    grade_level VARCHAR(50) NOT NULL,
    domain_id VARCHAR(50) NOT NULL,
    domain_name VARCHAR(255) NOT NULL,
    cluster_id VARCHAR(50) NOT NULL,
    cluster_name TEXT NOT NULL,
    standard_id VARCHAR(50) NOT NULL,
    standard_learning_objective_text TEXT NOT NULL
);

-- cc question database
CREATE TABLE common_core_math_questions (
    id VARCHAR(100) PRIMARY KEY,                        
    standard VARCHAR(50) NOT NULL,                      
    symbolic_struct TEXT,
    statement TEXT NOT NULL,
    new_symbolic_struct TEXT,
    answer VARCHAR(255) NOT NULL,
    tag VARCHAR(100),
    grade VARCHAR(20) NOT NULL,
    domain VARCHAR(20) NOT NULL,
    cluster VARCHAR(20) NOT NULL,
    standard_num VARCHAR(20) NOT NULL,
    standard_full VARCHAR(50) NOT NULL,
    question_sub_num_id INTEGER DEFAULT 0,
    question_order INTEGER DEFAULT 0,
    answer_type_hint TEXT NULL,
    answer_type VARCHAR(50),
    answer_type_source VARCHAR(50),
    is_followup BOOLEAN DEFAULT FALSE,
    parent_id VARCHAR(100) NULL,
    symbolic_struct_source TEXT,
        parsed_symbolic_struct JSONB,
    parsed_symbolic_struct_json JSONB,
    
    computed_answer_sympy VARCHAR(255),
    computed_answer VARCHAR(255),
    answer_verification_status VARCHAR(50),
    answer_verification_detail TEXT,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_math_questions_standard ON common_core_math_questions(standard_full);
CREATE INDEX idx_math_questions_grade ON common_core_math_questions(grade);
CREATE INDEX idx_math_questions_parent ON common_core_math_questions(parent_id) WHERE parent_id IS NOT NULL;
CREATE INDEX idx_math_questions_parsed_json ON common_core_math_questions USING gin (parsed_symbolic_struct);


CREATE INDEX idx_cc_topics_grade ON common_core_topics(grade);
CREATE INDEX idx_cc_descriptions_standard ON common_core_descriptions(standard_id);

