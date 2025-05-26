class Caddy():
    def addDoman(domain:str,url:str):
        with open('/etc/caddy/Caddyfile', 'a') as caddyfile:
            caddyfile.write(f"{domain} {{\n")
            caddyfile.write(f"    reverse_proxy {url}\n")
            caddyfile.write("}\n")
        print(f"Added domain {domain} with URL {url} to Caddyfile.")
    def reloadCaddy():
        import subprocess
        try:
            subprocess.run(["caddy", "reload"], check=True)
            print("Caddy reloaded successfully.")
        except subprocess.CalledProcessError as e:
            print(f"Error reloading Caddy: {e}")
            
