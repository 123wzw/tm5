import os
import sys
import requests
from typing import Iterator
from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'prolog-engine'))

from fact_loader import FactLoader, generate_mock_architecture_facts_streaming


class StreamingFactLoader:
    def __init__(self, prolog_engine_url: str = None):
        self.prolog_engine_url = prolog_engine_url or os.getenv(
            "PROLOG_ENGINE_URL", "http://localhost:5000"
        )
        self.neo4j_loader = FactLoader()
        self.batch_size = 1000
    
    def load_from_neo4j_streaming(self, batch_size: int = 1000) -> bool:
        self.batch_size = batch_size
        
        if not self.neo4j_loader.connect():
            print("Failed to connect to Neo4j")
            return False
        
        try:
            batch = []
            total_count = 0
            
            for fact in self.neo4j_loader.load_all_facts_streaming():
                batch.append(fact)
                
                if len(batch) >= self.batch_size:
                    self._send_batch(batch)
                    total_count += len(batch)
                    print(f"Loaded {total_count} facts...")
                    batch = []
            
            if batch:
                self._send_batch(batch)
                total_count += len(batch)
            
            print(f"Successfully loaded {total_count} facts total")
            return True
            
        finally:
            self.neo4j_loader.close()
    
    def _send_batch(self, facts: list) -> None:
        try:
            response = requests.post(
                f"{self.prolog_engine_url}/facts/load/streaming",
                json={"facts": facts},
                timeout=60
            )
            response.raise_for_status()
        except Exception as e:
            print(f"Error sending batch: {e}")
            raise
    
    def load_from_file_streaming(self, filepath: str, batch_size: int = 1000) -> bool:
        self.batch_size = batch_size
        
        if not os.path.exists(filepath):
            print(f"File not found: {filepath}")
            return False
        
        batch = []
        total_count = 0
        
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('%'):
                    batch.append(line)
                    
                    if len(batch) >= self.batch_size:
                        self._send_batch(batch)
                        total_count += len(batch)
                        print(f"Loaded {total_count} facts...")
                        batch = []
        
        if batch:
            self._send_batch(batch)
            total_count += len(batch)
        
        print(f"Successfully loaded {total_count} facts from file")
        return True
    
    def load_mock_data(self, batch_size: int = 1000) -> bool:
        self.batch_size = batch_size
        batch = []
        total_count = 0
        
        for fact in generate_mock_architecture_facts_streaming():
            batch.append(fact)
            
            if len(batch) >= self.batch_size:
                self._send_batch(batch)
                total_count += len(batch)
                print(f"Loaded {total_count} facts...")
                batch = []
        
        if batch:
            self._send_batch(batch)
            total_count += len(batch)
        
        print(f"Successfully loaded {total_count} mock facts")
        return True
    
    def export_from_neo4j_to_file(self, output_file: str) -> int:
        if not self.neo4j_loader.connect():
            print("Failed to connect to Neo4j")
            return 0
        
        try:
            return self.neo4j_loader.export_to_facts_file(output_file)
        finally:
            self.neo4j_loader.close()


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="Streaming fact loader for rule engine")
    parser.add_argument("--source", choices=["neo4j", "file", "mock"], default="mock",
                        help="Source of facts")
    parser.add_argument("--file", help="Path to facts file (for --source file)")
    parser.add_argument("--batch-size", type=int, default=1000,
                        help="Batch size for sending facts")
    parser.add_argument("--engine-url", help="Prolog engine URL")
    parser.add_argument("--export-only", action="store_true",
                        help="Only export Neo4j data to file, don't load to engine")
    parser.add_argument("--export-file", default="./facts_export.pl",
                        help="Output file for export")
    
    args = parser.parse_args()
    
    loader = StreamingFactLoader(args.engine_url)
    
    if args.export_only:
        print(f"Exporting Neo4j data to {args.export_file}...")
        count = loader.export_from_neo4j_to_file(args.export_file)
        print(f"Exported {count} facts")
        return
    
    if args.source == "neo4j":
        print(f"Loading facts from Neo4j (batch size: {args.batch_size})...")
        loader.load_from_neo4j_streaming(args.batch_size)
    elif args.source == "file":
        if not args.file:
            print("Error: --file is required when using --source file")
            sys.exit(1)
        print(f"Loading facts from file {args.file} (batch size: {args.batch_size})...")
        loader.load_from_file_streaming(args.file, args.batch_size)
    else:
        print(f"Loading mock facts (batch size: {args.batch_size})...")
        loader.load_mock_data(args.batch_size)


if __name__ == "__main__":
    main()
