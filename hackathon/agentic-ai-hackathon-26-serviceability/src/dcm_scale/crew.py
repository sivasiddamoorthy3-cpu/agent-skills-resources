from anyio import Path
import yaml
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai.agents.agent_builder.base_agent import BaseAgent
from typing import Any, Dict, List
from dcm_scale.tools.teams_alert_tool import TeamsTools
import os
#from mcp import StdioServerParameters

@CrewBase
class DcmScale():
    """DcmScale crew"""

    mcp_server_params = [
    # # Streamable HTTP Server
    {
        "url": "http://localhost:8081/mcp", ## run this server in your local machine `export kubeconfig and run `npx -y kubernetes-mcp-server@latest --port 8081`
        "transport": "streamable-http"
    },
    {
        "url": "http://localhost:8084/mcp", ## run this server in your local machine `export DT_ENVIRONMENT=https://puj58475.apps.dynatrace.com/ and run `npx -y @dynatrace-oss/dynatrace-mcp-server@latest --server -p 8084`
        "transport": "streamable-http"
    },
    {
        "url": "http://localhost:8000/mcp", ## run this server in your local machine `uvx mcp-http-bridge --command "docker run --rm -i --init -e CONFLUENCE_URL=$CONFLUENCE_URL -e CONFLUENCE_PERSONAL_TOKEN=$CONFLUENCE_PERSONAL_TOKEN -e CONFLUENCE_SSL_VERIFY=false deep-nexus.fln.delllabs.net:8085/x-mcp/mcp-confluence --port 8000"
        "transport": "streamable-http"
    },
    # # StdIO Server
    # StdioServerParameters(
    #     command="docker",
    #     args=[
    #     "run",
    #     "-i",
    #     "--rm",
    #     "-p",
    #     "8085:8085",
    #     "--name",
    #     "confluence-server",
    #     "--network=host",
    #     "-e", "CONFLUENCE_URL=https://confluence.cec.lab.emc.com/",
    #     "-e", "CONFLUENCE_PERSONAL_TOKEN=<REDACTED_CONFLUENCE_TOKEN>",
    #     "-e", "CONFLUENCE_SSL_VERIFY=false",
    #     "-e", "CONFLUENCE_USERNAME=Himani.Relan@dell.com",
    #     "deep-nexus.fln.delllabs.net:8085/x-mcp/mcp-confluence"
    #   ],
    # )
    ]

    mcp_connect_timeout = 60  # 60 seconds timeout for all MCP connections
    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    alert_tool = TeamsTools()

    # MCP_AVAILABLE flag to check if MCP tools should be enabled or not based on env variable.
    # MCP_AVAILABLE = True if os.getenv("ENABLE_MCP", "false").lower() == "true" else False
    MCP_AVAILABLE = os.getenv("ENABLE_MCP", "false").lower() == "true"

    @agent
    def log_analysis_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['log_analysis_agent'], # type: ignore[index]
            verbose=True,
            tools=self.get_mcp_tools('pods_log') if self.MCP_AVAILABLE else [],
        )
    
    @agent
    def analyst_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['analyst_agent'], # type: ignore[index]
            verbose=True,
            tools=self.get_mcp_tools('confluence_search') if self.MCP_AVAILABLE else [],
        )

    def _load_yaml(path: str | Path) -> Dict[str, Any]:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    
    @agent
    def alert_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['alert_agent'], # type: ignore[index]
            verbose=True,
            tools=[self.alert_tool.teams_webhook_alert],
        )

    # @task
    # def metrics_analysis_task(self) -> Task:
    #     return Task(
    #         config=self.tasks_config['metrics_analysis_task'], # type: ignore[index]
    #         output_file='metric_summary.csv',
    #     )
    # @agent
    # def remediation_agent(self) -> Agent:
    #     return Agent(
    #         config=self.agents_config['remediation_agent'], # type: ignore[index]
    #         verbose=True,
    #         tools=self.get_mcp_tools('confluence_search'),
    #     )
    
    # @agent
    # def metrics_analysis_agent(self) -> Agent:
    #     return Agent(
    #         config=self.agents_config['metrics_analysis_agent'], # type: ignore[index]
    #         verbose=True,
    #         tools=self.get_mcp_tools('execute_dql'),
    #         max_retries=1,
    #         async_execution=False,
    #     )
    
    # @task
    # def metrics_analysis_task(self) -> Task:
    #     return Task(
    #         config=self.tasks_config['metrics_analysis_task'], # type: ignore[index]
    #         output_file='metric_summary.csv',
    #     )

    @task
    def log_analysis_task(self) -> Task:
        return Task(
            config=self.tasks_config['log_analysis_task'], # type: ignore[index]
            # output_file="log_analysis.md",
        )

    # @task
    # def remediation_task(self) -> Task:
    #     return Task(
    #         config=self.tasks_config['remediation_task'], # type: ignore[index]
    #         output_file="remediation.md",
    #     )
    
    @task
    def analyst_task(self) -> Task:
        return Task(
            config=self.tasks_config['analyst_task'], # type: ignore[index]
            output_file="analysis.md",
        )
    
    @task
    def send_teams_alert_task(self) -> Task:
        return Task(
            config=self.tasks_config['send_teams_alert_task'], # type: ignore[index]
            output_file="alert_output.txt",
        )

    @crew
    def crew(self) -> Crew:
        """Creates the DcmScale crew"""
        return Crew(
            agents=self.agents, # Automatically created by the @agent decorator
            tasks=self.tasks, # Automatically created by the @task decorator
            process=Process.sequential,
            verbose=True,
        )
