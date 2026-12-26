CREATE TABLE graph_versions (
 generation TEXT PRIMARY KEY, scope TEXT NOT NULL, completed DOUBLE PRECISION NOT NULL
);
CREATE TABLE graph_nodes (
 generation TEXT REFERENCES graph_versions, title TEXT, depth INTEGER NOT NULL,
 status TEXT NOT NULL, description TEXT NOT NULL, wikidata TEXT, target TEXT,
 PRIMARY KEY(generation,title)
);
CREATE TABLE graph_edges (
 generation TEXT, parent TEXT, child TEXT,
 PRIMARY KEY(generation,parent,child),
 FOREIGN KEY(generation,parent) REFERENCES graph_nodes,
 FOREIGN KEY(generation,child) REFERENCES graph_nodes
);
CREATE INDEX graph_parents ON graph_edges(generation,child);
CREATE TABLE graph_skipped (
 generation TEXT, parent TEXT, child TEXT,
 PRIMARY KEY(generation,parent,child),
 FOREIGN KEY(generation,parent) REFERENCES graph_nodes
);
CREATE TABLE active_graph (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 generation TEXT NOT NULL REFERENCES graph_versions
);
