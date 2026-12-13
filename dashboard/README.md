# Local dashboard

The dashboard supports two modes:

- `Local`: reads `data/dashboard_incidents.json` and does not require AWS.
- `AWS DynamoDB`: reads the deployed IncidentTable using the local AWS CLI
  profile. AWS credentials are never stored in this project.

From the repository root:

```powershell
python -m pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

It displays incident counts, severity, category, affected services, filters,
incident details, and the number of raw events represented by each incident
group. The dashboard automatically discovers the IncidentTable from the
`cloudwatch-sentinel` CloudFormation stack when AWS mode is selected.
