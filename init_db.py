from pathlib import Path

import pymysql

from config import DB_CONFIG


def main():
    # DELIMITER — SQL клиентінің нұсқауы. Серверге дайын сұраныстар жіберіледі.
    connection = pymysql.connect(**DB_CONFIG)
    try:
        delimiter = ';'
        lines = []
        with connection.cursor() as cursor:
            sql_file = Path(__file__).with_name('database.sql')
            for line in sql_file.read_text(encoding='utf-8').splitlines():
                line = line.strip()
                if not line or line.startswith('--'):
                    continue
                if line.startswith('DELIMITER '):
                    delimiter = line.split()[1]
                    continue
                lines.append(line)
                if line.endswith(delimiter):
                    statement = '\n'.join(lines)[:-len(delimiter)]
                    cursor.execute(statement)
                    lines.clear()
        connection.commit()
    except pymysql.MySQLError:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == '__main__':
    try:
        main()
    except pymysql.MySQLError as error:
        raise SystemExit(f'Деректер қорын дайындау қатесі ({error.args[0]}).')
    print('medclinic_db дайын. Оқу аккаунты: admin@medclinic.test.')
