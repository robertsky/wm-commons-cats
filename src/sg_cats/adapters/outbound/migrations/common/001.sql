CREATE TABLE jobs (
 id TEXT PRIMARY KEY, inputs TEXT NOT NULL, state TEXT NOT NULL,
 generation INTEGER NOT NULL DEFAULT 0, owner TEXT, until_at DOUBLE PRECISION,
 privacy INTEGER NOT NULL DEFAULT 0, security INTEGER NOT NULL DEFAULT 0,
 revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE proposals (
 job TEXT REFERENCES jobs, revision INTEGER, body TEXT NOT NULL,
 PRIMARY KEY(job,revision)
);
CREATE TABLE decisions (
 job TEXT, revision INTEGER, outcome TEXT NOT NULL, operator TEXT NOT NULL,
 at DOUBLE PRECISION NOT NULL, PRIMARY KEY(job, revision),
 FOREIGN KEY(job, revision) REFERENCES proposals
);
CREATE TABLE quota (
 bucket TEXT, window_start BIGINT, used INTEGER NOT NULL,
 PRIMARY KEY(bucket, window_start)
);
CREATE TABLE attempts (
 job TEXT REFERENCES jobs, generation INTEGER, bucket TEXT, window_start BIGINT,
 state TEXT NOT NULL, PRIMARY KEY(job,generation),
 FOREIGN KEY(bucket,window_start) REFERENCES quota
);
CREATE TABLE deletions (
 artifact TEXT PRIMARY KEY, class TEXT NOT NULL, due DOUBLE PRECISION,
 deleted_at DOUBLE PRECISION
);
