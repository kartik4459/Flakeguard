from flaky_example import unreliable_operation


def main():
    total_runs = 20
    passes = 0
    failures = 0

    for run_number in range(1, total_runs + 1):
        if unreliable_operation():
            passes += 1
            print(f"Run {run_number}: PASS")
        else:
            failures += 1
            print(f"Run {run_number}: FAIL")

    failure_percentage = failures / total_runs * 100

    print("\nExperiment summary")
    print(f"Total executions: {total_runs}")
    print(f"Passes: {passes}")
    print(f"Failures: {failures}")
    print(f"Failure percentage: {failure_percentage:.1f}%")


if __name__ == "__main__":
    main()
