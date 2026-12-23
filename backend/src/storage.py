from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, Session
from typing import List, Dict, Optional
from src.config import Config
from src.models import Base, Issue

class Storage:
    def __init__(self):
        db_path = Config.STORAGE_FILE
        if db_path.endswith(".json"):
            db_path = db_path[: -len(".json")] + ".db"
        self.engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.create_tables()

    def get_session(self) -> Session:
        return self.SessionLocal()

    def load_data(self) -> List[Dict]:
        """
        Returns all issues as dictionaries.
        """
        session = self.get_session()
        try:
            issues = session.query(Issue).all()
            return [issue.to_dict() for issue in issues]
        finally:
            session.close()

    def create_tables(self):
        """Creates the issues table, or brings an older one up to date."""
        inspector = inspect(self.engine)
        if inspector.has_table("issues"):
            columns = {c["name"] for c in inspector.get_columns("issues")}
            unique_number = any(
                i["unique"] and i["column_names"] == ["number"]
                for i in inspector.get_indexes("issues")
            )
            with self.engine.begin() as conn:
                if "repository" not in columns:
                    conn.execute(text("ALTER TABLE issues ADD COLUMN repository TEXT"))
                if "manual_correction" not in columns:
                    conn.execute(text("ALTER TABLE issues ADD COLUMN manual_correction BOOLEAN DEFAULT 0"))
                if unique_number:
                    # Two repositories can both have an issue #1.
                    conn.execute(text("DROP INDEX ix_issues_number"))
                    conn.execute(text("CREATE INDEX ix_issues_number ON issues (number)"))

        Base.metadata.create_all(bind=self.engine)

    def save_issue_result(self, issue_id, result_data):
        """Saves or updates the analysis result in the database."""
        self.bulk_save([{**result_data, "id": int(issue_id)}])

    def bulk_save(self, issues_data: List[Dict]):
        """
        Saves multiple issues at once.
        """
        session = self.get_session()
        try:
            for data in issues_data:
                issue = session.query(Issue).filter(Issue.id == data["id"]).first()
                if not issue:
                    issue = Issue(id=data["id"])
                    session.add(issue)
                
                # Update fields
                if "number" in data: issue.number = data.get("number")
                if "title" in data: issue.title = data.get("title")
                if "body" in data: issue.body = data.get("body")
                if "state" in data: issue.state = data.get("state")
                if "created_at" in data: issue.created_at = data.get("created_at")
                if "html_url" in data: issue.html_url = data.get("html_url")
                
                # Only update status if it's new, or forcing update
                if not issue.status:
                     issue.status = "new"
                
                # If triage data is present in input, update it
                if "predicted_label" in data:
                    issue.predicted_label = data["predicted_label"]
                if "priority_score" in data:
                    issue.priority_score = data["priority_score"]
                if "status" in data:
                    issue.status = data["status"]
                if "repository" in data:
                    issue.repository = data["repository"]
                if "manual_correction" in data:
                    issue.manual_correction = data["manual_correction"]

            session.commit()
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
