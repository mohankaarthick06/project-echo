import argparse

from pydantic import TypeAdapter, ValidationError

from app.config import Settings
from app.db import Base, make_sessions
from app.models import Organization, Project
from app.schemas import ScopeId


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Project Echo's database")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="Create the initial database schema")
    provision = commands.add_parser("provision-project", help="Create an organization and project if missing")
    provision.add_argument("organization_id")
    provision.add_argument("project_id")
    provision.add_argument("--organization-name")
    provision.add_argument("--project-name")
    args = parser.parse_args()
    sessions = make_sessions(Settings().resolved_database_url())

    if args.command == "init-db":
        Base.metadata.create_all(sessions.kw["bind"])
        print("Database schema initialized.")
        return

    try:
        scope = TypeAdapter(ScopeId)
        organization_id = scope.validate_python(args.organization_id)
        project_id = scope.validate_python(args.project_id)
    except ValidationError as exc:
        parser.error(exc.errors()[0]["msg"])
    organization_name = args.organization_name or organization_id
    project_name = args.project_name or project_id
    if len(organization_name) > 255 or len(project_name) > 255:
        parser.error("Organization and project names must be at most 255 characters.")

    with sessions.begin() as session:
        if session.get(Organization, organization_id) is None:
            session.add(Organization(id=organization_id, name=organization_name))
            session.flush()
        if session.get(Project, (organization_id, project_id)) is None:
            session.add(Project(id=project_id, organization_id=organization_id, name=project_name))
    print(f"Project {project_id} is available in organization {organization_id}.")


if __name__ == "__main__":
    main()
