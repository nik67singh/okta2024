import readline  # noqa: F401  # enables arrow-key/line editing for console.input()
from python_on_whales import docker
from python_on_whales.exceptions import NoSuchContainer, DockerException
from okta_one_cli.commands.dev_commands.launch import (
    API_CONTAINER_NAME,
    AGENT_CONTAINER_NAME,
    REDIS_CONTAINER_NAME,
    POSTGRES_CONTAINER_NAME,
    FRONTEND_CONTAINER_NAME,
    MANAGED_IMAGES,
    MANAGED_VOLUMES,
)
from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.console import console, print_dim, print_error, print_info, print_success, prompt_yes_no


def stop_main(args):
    clean = getattr(args, "clean", False)

    if clean:
        if not prompt_yes_no(
            "--clean will also remove dev launch's images, volumes, and stored config "
            "(you'll need to run 'okta-one dev bootstrap' again). Continue?",
            default=False,
        ):
            print_info("Aborted.")
            return

    console.print("Stopping Okta One containers...")

    containers_to_stop = [
        API_CONTAINER_NAME,
        AGENT_CONTAINER_NAME,
        REDIS_CONTAINER_NAME,
        POSTGRES_CONTAINER_NAME,
        FRONTEND_CONTAINER_NAME,
    ]

    for name in containers_to_stop:
        try:
            container = docker.container.inspect(name)
            if container.state.running:
                console.print(f"Stopping '{name}'...")
                container.stop()
                print_success(f"'{name}' stopped.")
            else:
                print_dim(f"'{name}' is not running (status: {container.state.status}). Skipping.")
            if clean:
                container.remove(force=True)
                print_success(f"'{name}' removed.")
        except NoSuchContainer:
            print_dim(f"'{name}' not found. Skipping.")
        except DockerException as e:
            print_error(f"Failed to stop '{name}'. Error: {e}")

    if not clean:
        OktaOneConfig().clear_current_url()
        console.print("Done.")
        return

    console.print("Removing images created by 'dev launch'...")
    for image in MANAGED_IMAGES:
        try:
            docker.image.remove(image, force=True)
            print_success(f"Image '{image}' removed.")
        except DockerException as e:
            print_error(f"Failed to remove image '{image}'. Error: {e}")

    console.print("Removing volumes created by 'dev launch'...")
    for volume in MANAGED_VOLUMES:
        try:
            docker.volume.remove(volume)
            print_success(f"Volume '{volume}' removed.")
        except DockerException as e:
            print_error(f"Failed to remove volume '{volume}'. Error: {e}")

    config_path = OktaOneConfig().path
    if config_path.is_file():
        config_path.unlink()
        console.print(f"Removed stored config at {config_path}.")

    console.print("Done.")
