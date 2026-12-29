from messenger import send_update
from my_teams import refresh_rankings

def main():
    refresh_rankings()
    send_update()

if __name__ == "__main__":
    main()