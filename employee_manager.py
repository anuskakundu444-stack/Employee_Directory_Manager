
import json
import os
from datetime import datetime

# ==========================================
# EMPLOYEE DIRECTORY MANAGER
# Dictionary + Tuple + CRUD + File Handling
# ==========================================

FILE_NAME = "employees.json"


# ------------------------------------------
# INPUT VALIDATION FUNCTIONS
# ------------------------------------------

def get_non_empty(prompt):

    while True:
        value = input(prompt).strip()

        if value:
            return value

        print("Input cannot be empty!")


def get_salary(prompt):

    while True:
        try:
            salary = float(input(prompt))

            if salary > 0:
                return salary

            print("Salary must be greater than zero!")

        except ValueError:
            print("Please enter a valid numeric salary!")


def get_valid_date(prompt):

    while True:
        date = input(prompt).strip()

        try:
            datetime.strptime(date, "%d-%m-%Y")
            return date

        except ValueError:
            print("Invalid date! Use DD-MM-YYYY format.")


# ------------------------------------------
# LOAD EMPLOYEE RECORDS
# ------------------------------------------

def load_employees():

    if os.path.exists(FILE_NAME):

        try:
            with open(FILE_NAME, "r") as file:
                data = json.load(file)

            for emp_id, details in data.items():
                details["Dates"] = tuple(details["Dates"])

            print("Employee records loaded successfully!")
            return data

        except (json.JSONDecodeError, TypeError, KeyError):
            print("Error reading employee file!")
            return {}

    return {}


# ------------------------------------------
# SAVE EMPLOYEE RECORDS
# ------------------------------------------

def save_employees():

    data = {}

    for emp_id, details in employee_directory.items():

        data[emp_id] = details.copy()
        data[emp_id]["Dates"] = list(details["Dates"])

    with open(FILE_NAME, "w") as file:
        json.dump(data, file, indent=4)


# ------------------------------------------
# ADD EMPLOYEE
# ------------------------------------------

def add_employee():

    print("\n========== ADD EMPLOYEE ==========")

    emp_id = get_non_empty("Enter Employee ID: ").upper()

    if emp_id in employee_directory:
        print("Employee ID already exists!")
        return

    name = get_non_empty("Enter Employee Name: ")
    department = get_non_empty("Enter Department: ")
    salary = get_salary("Enter Salary: ")

    dob = get_valid_date("Enter Date of Birth (DD-MM-YYYY): ")
    joining_date = get_valid_date("Enter Joining Date (DD-MM-YYYY): ")

    employee_dates = (dob, joining_date)

    employee_directory[emp_id] = {
        "Name": name,
        "Department": department,
        "Salary": salary,
        "Dates": employee_dates
    }

    save_employees()

    print("\nEmployee added successfully!")


# ------------------------------------------
# VIEW ALL EMPLOYEES
# ------------------------------------------

def view_employees():

    if not employee_directory:
        print("\nNo employee records found!")
        return

    print("\n" + "=" * 105)

    print(
        f"{'ID':<10}"
        f"{'NAME':<20}"
        f"{'DEPARTMENT':<18}"
        f"{'SALARY':<13}"
        f"{'DOB':<17}"
        f"{'JOINING DATE':<17}"
    )

    print("=" * 105)

    for emp_id, details in employee_directory.items():

        print(
            f"{emp_id:<10}"
            f"{details['Name']:<20}"
            f"{details['Department']:<18}"
            f"{details['Salary']:<13.2f}"
            f"{details['Dates'][0]:<17}"
            f"{details['Dates'][1]:<17}"
        )

    print("=" * 105)


# ------------------------------------------
# SEARCH EMPLOYEE
# ------------------------------------------

def search_employee():

    emp_id = input("\nEnter Employee ID: ").strip().upper()

    if emp_id in employee_directory:

        details = employee_directory[emp_id]

        print("\n========== EMPLOYEE DETAILS ==========")

        print("Employee ID :", emp_id)
        print("Name        :", details["Name"])
        print("Department  :", details["Department"])
        print("Salary      :", details["Salary"])
        print("Date of Birth:", details["Dates"][0])
        print("Joining Date:", details["Dates"][1])

    else:
        print("Employee not found!")


# ------------------------------------------
# UPDATE EMPLOYEE
# ------------------------------------------

def update_employee():

    emp_id = input("\nEnter Employee ID: ").strip().upper()

    if emp_id not in employee_directory:
        print("Employee not found!")
        return

    details = employee_directory[emp_id]

    print("\n1. Update Name")
    print("2. Update Department")
    print("3. Update Salary")
    print("4. Update Date of Birth")
    print("5. Update Joining Date")

    choice = input("Enter your choice: ").strip()

    if choice == "1":
        details["Name"] = get_non_empty("Enter New Name: ")

    elif choice == "2":
        details["Department"] = get_non_empty("Enter New Department: ")

    elif choice == "3":
        details["Salary"] = get_salary("Enter New Salary: ")

    elif choice == "4":
        dob = get_valid_date("Enter New DOB: ")
        details["Dates"] = (dob, details["Dates"][1])

    elif choice == "5":
        joining_date = get_valid_date("Enter New Joining Date: ")
        details["Dates"] = (details["Dates"][0], joining_date)

    else:
        print("Invalid choice!")
        return

    save_employees()

    print("\nEmployee updated successfully!")


# ------------------------------------------
# DELETE EMPLOYEE
# ------------------------------------------

def delete_employee():

    emp_id = input("\nEnter Employee ID: ").strip().upper()

    if emp_id in employee_directory:

        confirm = input("Confirm deletion? (yes/no): ").strip().lower()

        if confirm == "yes":

            del employee_directory[emp_id]

            save_employees()

            print("Employee deleted successfully!")

        else:
            print("Deletion cancelled.")

    else:
        print("Employee not found!")


# ------------------------------------------
# MAIN MENU
# ------------------------------------------

def main():

    while True:

        print("\n" + "=" * 45)
        print("       EMPLOYEE DIRECTORY MANAGER")
        print("=" * 45)

        print("1. Add Employee")
        print("2. View All Employees")
        print("3. Search Employee")
        print("4. Update Employee")
        print("5. Delete Employee")
        print("6. Exit")

        print("=" * 45)

        choice = input("Enter your choice: ").strip()

        if choice == "1":
            add_employee()

        elif choice == "2":
            view_employees()

        elif choice == "3":
            search_employee()

        elif choice == "4":
            update_employee()

        elif choice == "5":
            delete_employee()

        elif choice == "6":
            print("\nThank you for using Employee Directory Manager!")
            break

        else:
            print("Invalid choice! Please select 1-6.")


# ------------------------------------------
# PROGRAM EXECUTION
# ------------------------------------------

employee_directory = load_employees()

main()
