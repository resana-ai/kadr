import argparse

from seed_demo import Config, access_token, ensure_org, sign_in


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Print TOKEN and ORG for the demo owner, for load tests and API exploration."
    )
    parser.add_argument("--platform", default="http://localhost:8080")
    parser.add_argument("--mailpit", default="http://localhost:8025")
    parser.add_argument("--password", default="Kadr-Demo-Pass-2026")
    parser.add_argument("--domain", default="demo.kadr.local")
    args = parser.parse_args()
    cfg = Config(args.platform, "", args.mailpit, args.password, args.domain)
    owner = sign_in(cfg, f"negar@{cfg.domain}", "Negar Ahmadi")
    print(f"ORG={ensure_org(owner)}")
    print(f"TOKEN={access_token(owner)}")


if __name__ == "__main__":
    main()
