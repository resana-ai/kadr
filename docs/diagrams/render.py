from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.custom import Custom
from diagrams.k8s.clusterconfig import HPA
from diagrams.k8s.compute import Cronjob, Deployment, Job, StatefulSet
from diagrams.k8s.network import Ingress, Netpol
from diagrams.k8s.podconfig import Secret
from diagrams.onprem.client import Client, Users
from diagrams.onprem.database import Postgresql
from diagrams.onprem.monitoring import Prometheus
from diagrams.onprem.network import Envoy, Internet
from diagrams.onprem.queue import Kafka
from diagrams.programming.framework import FastAPI, NextJs
from diagrams.programming.language import Python

HERE = Path(__file__).parent
MEDIA = HERE.parent / "media"
KADR = str(HERE / "icons" / "kadr.png")
RESANA = str(HERE / "icons" / "resana.png")

INK = "#0B1020"
PAPER = "#F6F4EF"
VIOLET = "#8B5CF6"
SKY = "#38BDF8"
COPPER = "#FF9A4D"
RED_COPPER = "#FF5C47"

GRAPH = {
    "bgcolor": PAPER,
    "fontname": "DejaVu Sans",
    "fontcolor": INK,
    "fontsize": "22",
    "pad": "0.6",
    "nodesep": "0.7",
    "ranksep": "1.1",
}
NODE = {"fontname": "DejaVu Sans", "fontcolor": INK, "fontsize": "12"}


def cluster(color: str) -> dict[str, str]:
    return {
        "bgcolor": color + "14",
        "pencolor": color,
        "penwidth": "1.6",
        "style": "rounded",
        "fontname": "DejaVu Sans",
        "fontcolor": INK,
        "fontsize": "14",
        "margin": "18",
    }


def edge(color: str, label: str = "", style: str = "solid") -> Edge:
    return Edge(color=color, label=label, style=style, fontcolor=INK, fontsize="11", penwidth="1.4")


def architecture() -> None:
    with Diagram(
        "Kadr — ATS for hiring teams",
        filename=str(MEDIA / "architecture"),
        outformat="png",
        show=False,
        direction="LR",
        graph_attr=GRAPH,
        node_attr=NODE,
    ):
        candidates = Users("Candidates")
        recruiters = Users("Hiring teams")
        agents = Client("AI agents (MCP)")

        with Cluster("Kadr", graph_attr=cluster(VIOLET)):
            careers = NextJs("kadr-careers\npublic sites · portal")
            web = NextJs("kadr-web\nrecruiter app")
            api = FastAPI("kadr-api\nREST · MCP · internal")
            with Cluster("Workers", graph_attr=cluster(SKY)):
                publisher = Python("kadr-publisher")
                intake = Python("kadr-intake")
                screening = Python("kadr-screening")
            postgres = Postgresql("PostgreSQL\nRLS per tenant")
            kafka = Kafka("Kafka\nCloudEvents")

        with Cluster("Resana platform", graph_attr=cluster(COPPER)):
            platform = Custom(
                "identity · orgs · billing\nfiles · documents · comms\nAI gateway · audit", RESANA
            )

        boards = Internet("Job boards\nand channels")
        models = Internet("OpenRouter\nfree models")

        candidates >> edge(COPPER) >> careers
        recruiters >> edge(SKY) >> web
        agents >> edge(VIOLET, "OAuth") >> api
        careers >> edge(COPPER) >> api
        web >> edge(SKY) >> api
        api >> edge(INK) >> postgres
        api >> edge(VIOLET, "outbox") >> kafka
        kafka >> edge(VIOLET) >> [publisher, intake, screening]
        publisher >> edge(SKY, "internal API", "dashed") >> api
        [intake, screening] >> edge(SKY, style="dashed") >> api
        publisher >> edge(RED_COPPER) >> boards
        api >> edge(COPPER, "service calls") >> platform
        intake >> edge(COPPER, "parse · match · AI", "dashed") >> platform
        screening >> edge(COPPER, style="dashed") >> platform
        platform >> edge(RED_COPPER, "masked prompts") >> models


def deployment() -> None:
    with Diagram(
        "Kadr on Kubernetes",
        filename=str(MEDIA / "deployment"),
        outformat="png",
        show=False,
        direction="LR",
        graph_attr=GRAPH,
        node_attr=NODE,
    ):
        gateway = Envoy("Envoy Gateway\nHTTPRoute + TLS")
        with Cluster("namespace kadr", graph_attr=cluster(VIOLET)):
            route = Ingress("routes\nkadr · careers · api")
            with Cluster("Deployments", graph_attr=cluster(SKY)):
                web = Deployment("web")
                careers = Deployment("careers")
                api = Deployment("api")
                workers = Deployment("publisher\nintake\nscreening")
            autoscale = HPA("HPA · KEDA\nconsumer lag")
            migrate = Job("migrate\n(pre-upgrade hook)")
            crons = Cronjob("scheduled jobs\nreminders · retention")
            secrets = Secret("ExternalSecret")
            policy = Netpol("default-deny\nNetworkPolicy")
            with Cluster("CloudNativePG", graph_attr=cluster(INK)):
                database = StatefulSet("postgres × 3\npooler × 2")
            monitor = Prometheus("ServiceMonitor\nPrometheusRule")
        kafka = Kafka("Kafka cluster")
        platform = Custom("Resana platform", RESANA)
        product = Custom("Kadr", KADR)

        gateway >> edge(INK) >> route >> edge(INK) >> [web, careers, api]
        [web, careers] >> edge(SKY) >> api
        api >> edge(INK) >> database
        migrate >> edge(INK, style="dashed") >> database
        crons >> edge(INK, style="dashed") >> api
        api >> edge(VIOLET) >> kafka >> edge(VIOLET) >> workers
        autoscale >> edge(SKY, style="dotted") >> [api, workers]
        secrets >> edge(COPPER, style="dotted") >> [api, workers]
        monitor >> edge(RED_COPPER, style="dotted") >> [api, workers]
        policy >> edge(RED_COPPER, style="dotted") >> api
        [api, workers] >> edge(COPPER) >> platform
        product >> edge(VIOLET, style="invis") >> gateway


if __name__ == "__main__":
    MEDIA.mkdir(parents=True, exist_ok=True)
    architecture()
    deployment()
    print(f"rendered {MEDIA / 'architecture.png'} and {MEDIA / 'deployment.png'}")
