from kubernetes import client, config
def create_service_desa(nama_desa: str, port: int = 4500):
    config.load_kube_config()

    namespace = "desa"
    app_name = f"desa-{nama_desa}"

    service = client.V1Service(
        api_version="v1",
        kind="Service",
        metadata=client.V1ObjectMeta(
            name=app_name,
            namespace=namespace,
            labels={"app": app_name},
            annotations={
                "kubesphere.io/alias-name": f"desa {nama_desa}",
                "kubesphere.io/creator": "admin"
            }
        ),
        spec=client.V1ServiceSpec(
            selector={"app": app_name},
            type="NodePort",
            ports=[
                client.V1ServicePort(
                    name="http-1",
                    protocol="TCP",
                    port=port,
                    target_port=port
                    # nodePort will be auto-assigned unless explicitly set
                )
            ],
            session_affinity="None",
            external_traffic_policy="Cluster",
            ip_families=["IPv4"],
            ip_family_policy="SingleStack",
            internal_traffic_policy="Cluster"
        )
    )

    v1 = client.CoreV1Api()
    try:
        v1.create_namespaced_service(namespace=namespace, body=service)
        print(f"✅ Service '{app_name}' created.")
    except client.exceptions.ApiException as e:
        if e.status == 409:
            print(f"⚠️ Service '{app_name}' already exists.")
        else:
            print(f"❌ Error creating service: {e}")

def create_deployment_fixed_pvc(nama_desa: str, image: str):
    config.load_kube_config()

    namespace = "desa"
    app_name = f"desa-{nama_desa}"
    container_name = f"container-{nama_desa[:6]}"
    mount_path = f"/app/desa-template-{nama_desa}"  # 🔥 mountPath per desa

    deployment = client.V1Deployment(
        api_version="apps/v1",
        kind="Deployment",
        metadata=client.V1ObjectMeta(
            name=app_name,
            namespace=namespace,
            labels={"app": app_name},
            annotations={
                "deployment.kubernetes.io/revision": "1",
                "kubesphere.io/alias-name": "template1",
                "kubesphere.io/creator": "admin"
            }
        ),
        spec=client.V1DeploymentSpec(
            replicas=1,
            selector=client.V1LabelSelector(match_labels={"app": app_name}),
            template=client.V1PodTemplateSpec(
                metadata=client.V1ObjectMeta(
                    labels={"app": app_name},
                    annotations={
                        "kubesphere.io/creator": "admin",
                        "kubesphere.io/restartedAt": "2025-05-21T03:02:50.009Z",
                        "logging.kubesphere.io/logsidecar-config": "{}"
                    }
                ),
                spec=client.V1PodSpec(
                    containers=[
                        client.V1Container(
                            name=container_name,
                            image=image,
                            ports=[client.V1ContainerPort(
                                name="http-0",
                                container_port=4500,
                                protocol="TCP"
                            )],
                            volume_mounts=[client.V1VolumeMount(
                                name="volume-mtrg7t",
                                mount_path=mount_path  # 🔥 mountPath per desa
                            )],
                            image_pull_policy="Always",
                            resources=client.V1ResourceRequirements(),
                            termination_message_path="/dev/termination-log",
                            termination_message_policy="File"
                        )
                    ],
                    volumes=[client.V1Volume(
                        name="volume-mtrg7t",
                        persistent_volume_claim=client.V1PersistentVolumeClaimVolumeSource(
                            claim_name="desa"
                        )
                    )],
                    restart_policy="Always",
                    termination_grace_period_seconds=30,
                    dns_policy="ClusterFirst",
                    service_account_name="default",
                    security_context={},
                    scheduler_name="default-scheduler"
                )
            ),
            strategy=client.V1DeploymentStrategy(
                type="RollingUpdate",
                rolling_update=client.V1RollingUpdateDeployment(
                    max_unavailable="25%",
                    max_surge="25%"
                )
            ),
            revision_history_limit=10,
            progress_deadline_seconds=600
        )
    )

    apps_api = client.AppsV1Api()
    try:
        apps_api.create_namespaced_deployment(namespace=namespace, body=deployment)
        print(f"✅ Deployment '{app_name}' created with mountPath '{mount_path}'.")
    except client.exceptions.ApiException as e:
        if e.status == 409:
            print(f"⚠️ Deployment '{app_name}' already exists.")
        else:
            raise e
    except Exception as e:
        print(f"❌ Error creating deployment: {e}")
        raise e
    