"""Install the isolated training API without modifying the bar bot."""
from pathlib import Path
import shutil,subprocess
root=Path('/opt/bar-training')
(root/'state').mkdir(exist_ok=True)
(root/'state').chmod(0o700)
config=Path('/etc/caddy/Caddyfile')
before=config.read_text()
if '127.0.0.1:8769' not in before:
    needle='    reverse_proxy 127.0.0.1:8767'
    assert before.count(needle)==1
    after=before.replace(needle,'''    handle /training/* {
        reverse_proxy 127.0.0.1:8769
    }
    handle {
        reverse_proxy 127.0.0.1:8767
    }''')
    shutil.copyfile(config,root/'Caddyfile.before-training')
    config.write_text(after)
    check=subprocess.run(['caddy','validate','--config',str(config)],capture_output=True)
    if check.returncode:
        config.write_text(before)
        raise RuntimeError('Caddy configuration validation failed; original restored')
shutil.copyfile(root/'bar-training.service','/etc/systemd/system/bar-training.service')
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','--now','bar-training.service'],check=True)
subprocess.run(['systemctl','reload','caddy'],check=True)
print('Training API installed. Existing bot and price service preserved.')
