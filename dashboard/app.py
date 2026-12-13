"""Local CloudWatch Sentinel dashboard."""

from __future__ import annotations

import json
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import uuid4

import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
RICH_DATA_PATH = ROOT / "data" / "dashboard_incidents.json"
STATE_DATA_PATH = ROOT / "data" / "incidents.json"


def load_json(path: Path) -> Any:
    """Load JSON data, returning an empty value when unavailable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return []


def load_incidents() -> tuple[list[dict[str, Any]], str]:
    """Load rich dashboard data or adapt the local state store."""
    rich_data = load_json(RICH_DATA_PATH)
    if isinstance(rich_data, list) and rich_data:
        return rich_data, "Local dashboard sample data"

    state_data = load_json(STATE_DATA_PATH)
    if isinstance(state_data, dict):
        incidents = []
        for fingerprint, item in state_data.items():
            if not isinstance(item, dict):
                continue
            incidents.append(
                {
                    "fingerprint": fingerprint,
                    "category": item.get("category", "UNKNOWN"),
                    "severity": item.get("severity", "UNKNOWN"),
                    "services": item.get("services", []),
                    "event_count": item.get("event_count", 0),
                    "status": item.get("status", "UNKNOWN"),
                    "root_cause_hint": item.get("root_cause_hint", ""),
                }
            )
        if incidents:
            return incidents, "data/incidents.json"

    return [], "No local incident data"


def load_aws_incidents() -> tuple[list[dict[str, Any]], str]:
    """Read incidents from the deployed DynamoDB table."""
    import boto3

    region = os.getenv("AWS_REGION", "ap-south-1")
    table_name = os.getenv("INCIDENT_TABLE")

    if not table_name:
        cloudformation = boto3.client("cloudformation", region_name=region)
        response = cloudformation.describe_stacks(
            StackName=os.getenv("SAM_STACK_NAME", "cloudwatch-sentinel")
        )
        outputs = response["Stacks"][0].get("Outputs", [])
        table_name = next(
            output["OutputValue"]
            for output in outputs
            if output["OutputKey"] == "IncidentTableName"
        )

    table = boto3.resource("dynamodb", region_name=region).Table(table_name)
    items: list[dict[str, Any]] = []
    scan_kwargs: dict[str, Any] = {}
    while True:
        response = table.scan(**scan_kwargs)
        items.extend(response.get("Items", []))
        last_key = response.get("LastEvaluatedKey")
        if not last_key:
            break
        scan_kwargs["ExclusiveStartKey"] = last_key

    return items, f"AWS DynamoDB: {table_name}"


def send_test_incident_email() -> dict[str, Any]:
    """Create one unique AWS test incident and dispatch its notification."""
    import boto3

    region = os.getenv("AWS_REGION", "ap-south-1")
    log_group = "/cloudwatch-sentinel/application"
    log_stream = "order-service-stream"
    logs = boto3.client("logs", region_name=region)

    streams = logs.describe_log_streams(
        logGroupName=log_group,
        logStreamNamePrefix=log_stream,
    ).get("logStreams", [])
    stream = next(
        (item for item in streams if item.get("logStreamName") == log_stream),
        None,
    )
    if stream is None:
        logs.create_log_stream(
            logGroupName=log_group,
            logStreamName=log_stream,
        )
        sequence_token = None
    else:
        sequence_token = stream.get("uploadSequenceToken")

    unique_error = f"DashboardEmailTest-{uuid4().hex[:12]}"
    log_event = {
        "service": "DashboardTestService",
        "level": "ERROR",
        "message": "Dashboard notification test incident",
        "error_type": unique_error,
        "dependency": "DemoService",
    }
    put_kwargs: dict[str, Any] = {
        "logGroupName": log_group,
        "logStreamName": log_stream,
        "logEvents": [{
            "timestamp": int(time.time() * 1000),
            "message": json.dumps(log_event),
        }],
    }
    if sequence_token:
        put_kwargs["sequenceToken"] = sequence_token
    logs.put_log_events(**put_kwargs)

    time.sleep(15)
    response_file = boto3.client("lambda", region_name=region).invoke(
        FunctionName="cloudwatch-sentinel-notification-dispatcher",
        InvocationType="RequestResponse",
        Payload=b"{}",
    )
    raw_payload = response_file["Payload"].read()
    dispatcher_result = json.loads(raw_payload or "{}")
    body = dispatcher_result.get("body", "{}")
    if isinstance(body, str):
        body = json.loads(body)
    return {"fingerprint_hint": unique_error, **body}


def notify_selected_incident(incident: dict[str, Any]) -> str:
    """Send a manually requested notification for one selected incident."""
    import boto3

    region = os.getenv("AWS_REGION", "ap-south-1")
    cloudformation = boto3.client("cloudformation", region_name=region)
    response = cloudformation.describe_stacks(
        StackName=os.getenv("SAM_STACK_NAME", "cloudwatch-sentinel")
    )
    outputs = response["Stacks"][0].get("Outputs", [])
    topic_arn = next(
        output["OutputValue"]
        for output in outputs
        if output["OutputKey"] == "IncidentTopicArn"
    )

    payload = {
        "notification_type": "MANUAL_INCIDENT_ALERT",
        "fingerprint": incident["fingerprint"],
        "category": incident["category"],
        "severity": incident["severity"],
        "status": incident["status"],
        "event_count": incident["event_count"],
        "services": incident["services"],
        "root_cause_hint": incident["root_cause_hint"],
    }
    result = boto3.client("sns", region_name=region).publish(
        TopicArn=topic_arn,
        Subject="CloudWatch Sentinel: Manual Incident Alert",
        Message=json.dumps(payload, indent=2),
    )
    return result["MessageId"]


def normalize_incident(incident: dict[str, Any]) -> dict[str, Any]:
    """Give every dashboard row a predictable shape."""
    services = incident.get("services", [])
    if isinstance(services, str):
        services = [services]
    if isinstance(services, (set, tuple)):
        services = list(services)
    if not isinstance(services, list):
        services = []

    return {
        "fingerprint": str(incident.get("fingerprint", "UNKNOWN")),
        "category": str(incident.get("category", "UNKNOWN")),
        "severity": str(incident.get("severity", "UNKNOWN")),
        "services": services,
        "event_count": int(incident.get("event_count", 0) or 0),
        "status": str(incident.get("status", "UNKNOWN")),
        "root_cause_hint": str(incident.get("root_cause_hint", "")),
    }


st.set_page_config(
    page_title="CloudWatch Sentinel",
    page_icon="🛡️",
    layout="wide",
)

st.title("CloudWatch Sentinel")
st.caption("Local incident overview — AWS is not required for this dashboard")

if st.sidebar.button("Refresh data"):
    st.rerun()

with st.sidebar:
    data_source = st.radio("Data source", ["Local", "AWS DynamoDB"])

    if data_source == "AWS DynamoDB":
        st.divider()
        st.subheader("Notification test")
        if st.button("Send test incident email"):
            with st.spinner("Creating incident and sending notification..."):
                try:
                    notification_result = send_test_incident_email()
                    sent_count = notification_result.get("sent", 0)
                    if sent_count:
                        st.success(
                            f"Notification sent ({sent_count}). "
                            "Check both confirmed email inboxes."
                        )
                    else:
                        st.warning(
                            "Incident created, but no pending notification was "
                            "sent yet. Click Refresh data and try again."
                        )
                except Exception as error:
                    st.error(f"Could not send test incident: {error}")

if data_source == "AWS DynamoDB":
    try:
        raw_incidents, source = load_aws_incidents()
    except Exception as error:
        st.error(f"Could not load AWS incidents: {error}")
        raw_incidents, source = load_incidents()
        source = f"Local fallback ({source})"
else:
    raw_incidents, source = load_incidents()

incidents = [normalize_incident(item) for item in raw_incidents]

with st.sidebar:
    st.header("Dashboard controls")
    statuses = sorted({item["status"] for item in incidents})
    status_filter = st.multiselect("Status", statuses, default=statuses)
    severities = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
    severity_filter = st.multiselect(
        "Severity", severities, default=[item for item in severities if item in {
            incident["severity"] for incident in incidents
        }],
    )
    categories = sorted({item["category"] for item in incidents})
    category_filter = st.multiselect(
        "Category", categories, default=categories
    )
    service_filter = st.text_input(
        "Service contains", placeholder="e.g. OrderService"
    )
    fingerprint_filter = st.text_input(
        "Search fingerprint", placeholder="e.g. TIMEOUT"
    )
    st.caption(f"Data source: {source}")

filtered = [
    item
    for item in incidents
    if (
        item["status"] in status_filter
        and item["severity"] in severity_filter
        and item["category"] in category_filter
        and (
            not service_filter
            or any(
                service_filter.lower() in service.lower()
                for service in item["services"]
            )
        )
        and fingerprint_filter.lower() in item["fingerprint"].lower()
    )
]

open_count = sum(item["status"] == "OPEN" for item in filtered)
ongoing_count = sum(item["status"] == "ONGOING" for item in filtered)
resolved_count = sum(item["status"] in {"RESOLVED", "RECOVERED"} for item in filtered)
high_count = sum(item["severity"] in {"CRITICAL", "HIGH"} for item in filtered)

metric_columns = st.columns(4)
metric_columns[0].metric("Visible incidents", len(filtered))
metric_columns[1].metric("Open / ongoing", open_count + ongoing_count)
metric_columns[2].metric("Recovered", resolved_count)
metric_columns[3].metric("High priority", high_count)

total_events = sum(item["event_count"] for item in filtered)
st.caption(
    f"{total_events} raw error events represented by {len(filtered)} incident groups "
    f"({total_events / len(filtered):.1f} events per group)."
)

if not filtered:
    st.info("No incidents match the selected filters.")
    st.stop()

overview_tab, explorer_tab, simulator_tab = st.tabs(
    ["Overview", "Incident explorer", "Lifecycle simulator"]
)

with overview_tab:
    left, right = st.columns(2)
    with left:
        st.subheader("Incidents by category")
        st.bar_chart(Counter(item["category"] for item in filtered))

    with right:
        st.subheader("Incidents by severity")
        st.bar_chart(Counter(item["severity"] for item in filtered))

    st.subheader("Affected services")
    st.bar_chart(
        Counter(service for item in filtered for service in item["services"])
    )

with explorer_tab:
    st.subheader("Explore one incident")
    fingerprints = [item["fingerprint"] for item in filtered]
    selected_fingerprint = st.selectbox("Select an incident", fingerprints)
    selected = next(
        item for item in filtered if item["fingerprint"] == selected_fingerprint
    )

    detail_columns = st.columns(4)
    detail_columns[0].metric("Status", selected["status"])
    detail_columns[1].metric("Severity", selected["severity"])
    detail_columns[2].metric("Events", selected["event_count"])
    detail_columns[3].metric("Services", len(selected["services"]))

    st.write("**Affected services:** " + ", ".join(selected["services"]))
    st.write("**Root-cause hint:** " + selected["root_cause_hint"])
    st.json(selected)

    if data_source == "AWS DynamoDB":
        st.warning(
            "This sends a new email immediately and can create a duplicate alert."
        )
        if st.button("Send notification for this incident"):
            try:
                message_id = notify_selected_incident(selected)
                st.success(f"Notification sent. Message ID: {message_id}")
            except Exception as error:
                st.error(f"Could not send notification: {error}")

    st.subheader("Filtered incident table")
    table_rows = [
        {
            "Fingerprint": item["fingerprint"],
            "Category": item["category"],
            "Severity": item["severity"],
            "Status": item["status"],
            "Services": ", ".join(item["services"]),
            "Events": item["event_count"],
        }
        for item in filtered
    ]
    st.dataframe(table_rows, width="stretch", hide_index=True)

with simulator_tab:
    st.subheader("See the incident lifecycle")
    st.caption(
        "This simulator changes only the dashboard session. It does not write "
        "to DynamoDB or change your source files."
    )

    simulator_fingerprint = st.selectbox(
        "Incident to simulate", fingerprints, key="simulator_incident"
    )
    session_key = f"simulated_status_{simulator_fingerprint}"
    if session_key not in st.session_state:
        original = next(
            item for item in incidents
            if item["fingerprint"] == simulator_fingerprint
        )
        st.session_state[session_key] = original["status"]

    current_status = st.session_state[session_key]
    lifecycle_columns = st.columns(3)
    lifecycle_columns[0].metric("Current state", current_status)
    lifecycle_columns[1].metric(
        "Next normal state",
        "ONGOING" if current_status == "OPEN" else "RECOVERED",
    )
    lifecycle_columns[2].metric(
        "Meaning",
        "Active" if current_status in {"OPEN", "ONGOING"} else "Resolved",
    )

    action_columns = st.columns(3)
    if action_columns[0].button("Detect new event"):
        st.session_state[session_key] = "ONGOING"
        st.rerun()
    if action_columns[1].button("Evaluate recovery"):
        st.session_state[session_key] = "RECOVERED"
        st.rerun()
    if action_columns[2].button("Reset simulation"):
        original = next(
            item for item in incidents
            if item["fingerprint"] == simulator_fingerprint
        )
        st.session_state[session_key] = original["status"]
        st.rerun()

    st.info(
        "Typical flow: OPEN → ONGOING when another matching event arrives → "
        "RECOVERED after repeated recovery checks."
    )
