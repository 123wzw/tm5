import os
from typing import List, Dict, Any, Iterator, Callable
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()


class FactLoader:
    def __init__(self, uri: str = None, user: str = None, password: str = None):
        self.uri = uri or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = user or os.getenv("NEO4J_USER", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "password")
        self.driver = None
        self.page_size = 1000
    
    def connect(self) -> bool:
        try:
            self.driver = GraphDatabase.driver(
                self.uri, 
                auth=(self.user, self.password),
                max_connection_lifetime=30000,
                connection_acquisition_timeout=30000
            )
            self.driver.verify_connectivity()
            return True
        except Exception as e:
            print(f"Neo4j connection error: {e}")
            return False
    
    def close(self):
        if self.driver:
            self.driver.close()
    
    def load_all_facts(self) -> List[str]:
        facts = []
        for fact in self.load_all_facts_streaming():
            facts.append(fact)
        return facts
    
    def load_all_facts_streaming(self) -> Iterator[str]:
        yield from self._load_service_nodes_streaming()
        yield from self._load_component_nodes_streaming()
        yield from self._load_communication_edges_streaming()
        yield from self._load_dependency_edges_streaming()
        yield from self._load_layer_info_streaming()
    
    def _paginated_query(self, base_query: str, mapper: Callable, order_by: str) -> Iterator[str]:
        if not self.driver:
            return
        
        count_query = f"""
        {base_query}
        RETURN count(*) as total
        """
        
        total = 0
        try:
            with self.driver.session() as session:
                result = session.run(count_query)
                record = result.single()
                if record:
                    total = record["total"]
        except Exception as e:
            print(f"Count query error: {e}")
            return
        
        if total == 0:
            return
        
        pages = (total + self.page_size - 1) // self.page_size
        
        for page in range(pages):
            skip = page * self.page_size
            paginated_query = f"""
            {base_query}
            WITH *
            ORDER BY {order_by}
            SKIP {skip}
            LIMIT {self.page_size}
            """
            
            try:
                with self.driver.session() as session:
                    result = session.run(paginated_query)
                    for record in result:
                        try:
                            fact = mapper(record)
                            yield fact
                        except Exception as e:
                            print(f"Error mapping record: {e}, record: {record}")
            except Exception as e:
                print(f"Page {page} query error: {e}")
                continue
    
    def _load_service_nodes_streaming(self) -> Iterator[str]:
        query = """
        MATCH (s:Service)
        RETURN s.name as name, s.type as type, s.layer as layer
        """
        mapper = lambda r: f'service("{r["name"]}", "{r.get("type", "unknown")}", "{r.get("layer", "unknown")}").'
        yield from self._paginated_query(query, mapper, "name")
    
    def _load_component_nodes_streaming(self) -> Iterator[str]:
        query = """
        MATCH (c:Component)
        RETURN c.name as name, c.type as type, c.layer as layer, c.service as service
        """
        mapper = lambda r: f'component("{r["name"]}", "{r.get("type", "unknown")}", "{r.get("layer", "unknown")}", "{r.get("service", "")}").'
        yield from self._paginated_query(query, mapper, "name")
    
    def _load_communication_edges_streaming(self) -> Iterator[str]:
        query = """
        MATCH (a)-[c:CALLS]->(b)
        RETURN a.name as from, b.name as to, c.protocol as protocol
        """
        mapper = lambda r: f'calls("{r["from"]}", "{r["to"]}", "{r.get("protocol", "unknown")}").'
        yield from self._paginated_query(query, mapper, "from")
    
    def _load_dependency_edges_streaming(self) -> Iterator[str]:
        query = """
        MATCH (a)-[d:DEPENDS_ON]->(b)
        RETURN a.name as from, b.name as to, d.type as type
        """
        mapper = lambda r: f'depends_on("{r["from"]}", "{r["to"]}", "{r.get("type", "unknown")}").'
        yield from self._paginated_query(query, mapper, "from")
    
    def _load_layer_info_streaming(self) -> Iterator[str]:
        query = """
        MATCH (n)
        WHERE n.layer IS NOT NULL
        RETURN DISTINCT n.name as name, n.layer as layer
        """
        mapper = lambda r: f'layer("{r["name"]}", "{r["layer"]}").'
        yield from self._paginated_query(query, mapper, "name")
    
    def _load_service_nodes(self) -> List[str]:
        return list(self._load_service_nodes_streaming())
    
    def _load_component_nodes(self) -> List[str]:
        return list(self._load_component_nodes_streaming())
    
    def _load_communication_edges(self) -> List[str]:
        return list(self._load_communication_edges_streaming())
    
    def _load_dependency_edges(self) -> List[str]:
        return list(self._load_dependency_edges_streaming())
    
    def _load_layer_info(self) -> List[str]:
        return list(self._load_layer_info_streaming())
    
    def export_to_csv(self, output_dir: str = "./export") -> Dict[str, int]:
        import csv
        
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
        
        counts = {}
        
        exports = [
            ("services", self._load_service_nodes_streaming),
            ("components", self._load_component_nodes_streaming),
            ("calls", self._load_communication_edges_streaming),
            ("dependencies", self._load_dependency_edges_streaming),
            ("layers", self._load_layer_info_streaming),
        ]
        
        for name, loader in exports:
            filepath = os.path.join(output_dir, f"{name}.csv")
            count = 0
            with open(filepath, 'w', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['fact'])
                for fact in loader():
                    writer.writerow([fact])
                    count += 1
            counts[name] = count
            print(f"Exported {count} facts to {filepath}")
        
        return counts
    
    def export_to_facts_file(self, output_file: str = "./facts.pl") -> int:
        count = 0
        with open(output_file, 'w', encoding='utf-8') as f:
            for fact in self.load_all_facts_streaming():
                f.write(fact + "\n")
                count += 1
                if count % 10000 == 0:
                    print(f"Written {count} facts...")
        print(f"Total {count} facts written to {output_file}")
        return count
    
    def get_custom_facts(self, custom_query: str, mapper) -> List[str]:
        return list(self.get_custom_facts_streaming(custom_query, mapper))
    
    def get_custom_facts_streaming(self, custom_query: str, mapper) -> Iterator[str]:
        if not self.driver:
            return
        
        try:
            with self.driver.session() as session:
                result = session.run(custom_query)
                for record in result:
                    try:
                        fact = mapper(record)
                        yield fact
                    except Exception as e:
                        print(f"Error mapping record: {e}")
        except Exception as e:
            print(f"Custom query error: {e}")


def generate_mock_architecture_facts() -> List[str]:
    facts = [
        'service("order-service", "microservice", "backend").',
        'service("user-service", "microservice", "backend").',
        'service("payment-service", "microservice", "backend").',
        'service("api-gateway", "gateway", "backend").',
        'service("web-frontend", "frontend", "frontend").',
        'service("mobile-app", "frontend", "frontend").',
        
        'component("OrderController", "controller", "backend", "order-service").',
        'component("OrderRepository", "repository", "backend", "order-service").',
        'component("UserController", "controller", "backend", "user-service").',
        'component("UserRepository", "repository", "backend", "user-service").',
        'component("PaymentController", "controller", "backend", "payment-service").',
        'component("PaymentQueue", "queue", "backend", "payment-service").',
        'component("OrderDB", "database", "database", "order-service").',
        'component("UserDB", "database", "database", "user-service").',
        'component("PaymentDB", "database", "database", "payment-service").',
        'component("RabbitMQ", "message-queue", "infrastructure", "").',
        
        'layer("order-service", "backend").',
        'layer("user-service", "backend").',
        'layer("payment-service", "backend").',
        'layer("api-gateway", "backend").',
        'layer("web-frontend", "frontend").',
        'layer("mobile-app", "frontend").',
        'layer("OrderDB", "database").',
        'layer("UserDB", "database").',
        'layer("PaymentDB", "database").',
        'layer("RabbitMQ", "infrastructure").',
        
        'calls("web-frontend", "api-gateway", "http").',
        'calls("mobile-app", "api-gateway", "http").',
        'calls("api-gateway", "order-service", "http").',
        'calls("api-gateway", "user-service", "http").',
        'calls("order-service", "user-service", "http").',
        'calls("order-service", "payment-service", "amqp").',
        'calls("payment-service", "RabbitMQ", "amqp").',
        
        'calls("OrderRepository", "OrderDB", "jdbc").',
        'calls("UserRepository", "UserDB", "jdbc").',
        'calls("PaymentController", "PaymentDB", "jdbc").',
        
        'depends_on("order-service", "OrderDB", "database").',
        'depends_on("user-service", "UserDB", "database").',
        'depends_on("payment-service", "PaymentDB", "database").',
        'depends_on("payment-service", "RabbitMQ", "message-queue").',
    ]
    return facts


def generate_mock_architecture_facts_streaming() -> Iterator[str]:
    for fact in generate_mock_architecture_facts():
        yield fact


if __name__ == "__main__":
    loader = FactLoader()
    if loader.connect():
        print("Connected to Neo4j, starting streaming export...")
        loader.export_to_facts_file("./facts_export.pl")
        loader.export_to_csv("./csv_export")
        loader.close()
    else:
        print("Using mock architecture data")
        facts = generate_mock_architecture_facts()
        print(f"Generated {len(facts)} mock facts")
