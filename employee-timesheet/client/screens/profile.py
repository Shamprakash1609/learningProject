import streamlit as st

from api_client import ApiClient


def render_profile_page(client: ApiClient) -> None:
    profile = client.request("GET", "auth/profile")
    st.header("Profile")
    st.caption(f"Signed in as {profile['name']} · {profile['role']}")

    account_details = [
        ("User ID", profile["id"]),
        ("Name", profile["name"]),
        ("Email", profile["email"]),
        ("Role", profile["role"]),
        ("Account status", "Active" if profile["is_active"] else "Inactive"),
        ("Created", profile["created_at"]),
        ("Last updated", profile["updated_at"]),
    ]
    for label, value in account_details:
        st.write(f"**{label}:** {value}")

    assignment = profile.get("assignment")
    st.subheader("Project assignment")
    if assignment is None:
        st.write("No project assignment.")
        return

    assignment_details = [
        ("Project ID", assignment["project_id"]),
        ("Project", assignment["project_name"]),
        ("Project code", assignment["project_code"]),
        ("Project type", assignment["project_type"]),
        ("SWON/WON number", assignment["swon_won_number"]),
        ("Project manager ID", assignment["project_manager_id"]),
        ("Project manager", assignment["project_manager_name"]),
    ]
    for label, value in assignment_details:
        st.write(f"**{label}:** {value}")
