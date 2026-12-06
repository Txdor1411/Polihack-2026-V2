using UnityEngine;

namespace HoverSchool
{
    [DefaultExecutionOrder(-100)]
    [RequireComponent(typeof(Rigidbody))]
    public class PitchController : MonoBehaviour
    {
        [Header("Measured state")]
        [SerializeField] private float pitchRadians;
        [SerializeField] private float pitchDegrees;
        [SerializeField] private float pitchRateRadPerSecond;

        [Header("PD settings")]
        [SerializeField, Range(-20f, 20f)]
        private float targetPitchDegrees = 0f;

        [SerializeField, Min(0f)] private float kp = 0.20f;
        [SerializeField, Min(0f)] private float kd = 0.08f;

        [Header("Forward speed control")]
        [SerializeField] private bool controlForwardSpeed = false;
        [SerializeField] private float targetForwardSpeedMps = 0f;
        [SerializeField, Min(0f)] private float forwardSpeedGain = 0.5f;
        [SerializeField, Range(1f, 15f)] private float maxSpeedPitchDegrees = 10f;
        [SerializeField] private float forwardSpeedMps;
        [SerializeField] private float speedTargetPitchDegrees;

        [Header("Controller output")]
        [SerializeField] private float requestedPitchTorqueNm;

        [Header("Motor thrust targets")]
        [SerializeField] private float frontThrustPerMotorN;
        [SerializeField] private float rearThrustPerMotorN;

        private Rigidbody body;
        private F450Physics aircraft;

        public bool ControlsForwardSpeed => controlForwardSpeed;
        public float ForwardSpeedMps => forwardSpeedMps;
        public float TargetForwardSpeedMps => targetForwardSpeedMps;

        private void Awake()
        {
            body = GetComponent<Rigidbody>();
            aircraft = GetComponent<F450Physics>();
        }

        private void FixedUpdate()
        {
            UpdateForwardSpeedTarget();

            // Express world directions in the drone's coordinates.
            Quaternion worldToBody = Quaternion.Inverse(body.rotation);
            Vector3 localUp = worldToBody * Vector3.up;

            // Positive pitch means nose down.
            pitchRadians = Mathf.Atan2(-localUp.z, localUp.y);
            pitchDegrees = pitchRadians * Mathf.Rad2Deg;

            // Angular velocity around the drone's own X axis.
            Vector3 localAngularVelocity =
                worldToBody * body.angularVelocity;

            pitchRateRadPerSecond = localAngularVelocity.x;

            // PD controller: angle correction plus rotational damping.
            float desiredPitchDegrees = controlForwardSpeed
                ? speedTargetPitchDegrees
                : targetPitchDegrees;

            float targetPitchRadians = desiredPitchDegrees * Mathf.Deg2Rad;

            float pitchError = targetPitchRadians - pitchRadians;

            requestedPitchTorqueNm =
                kp * pitchError - kd * pitchRateRadPerSecond;

            // Convert requested torque into thrust targets.
            CalculateMotorThrusts();

            // Convert thrust targets into normalized motor commands.
            float frontCommand =
                CommandForThrust(frontThrustPerMotorN);

            float rearCommand =
                CommandForThrust(rearThrustPerMotorN);

            aircraft.SetCommand(0, frontCommand); // Front left
            aircraft.SetCommand(1, frontCommand); // Front right
            aircraft.SetCommand(2, rearCommand);  // Back right
            aircraft.SetCommand(3, rearCommand);  // Back left
        }

        private void UpdateForwardSpeedTarget()
        {
            Vector3 forwardWorld = body.rotation * Vector3.forward;
            Vector3 horizontalForward =
                Vector3.ProjectOnPlane(forwardWorld, Vector3.up).normalized;

            // Ground-relative speed along the horizontal heading, excluding descent.
            forwardSpeedMps = Vector3.Dot(body.linearVelocity, horizontalForward);

            float speedError = targetForwardSpeedMps - forwardSpeedMps;
            float desiredAcceleration = Mathf.Max(0f, forwardSpeedGain) * speedError;
            float gravity = Physics.gravity.magnitude;
            if (gravity < 0.0001f)
            {
                speedTargetPitchDegrees = 0f;
                return;
            }

            // The current mixer requests total thrust approximately mg, so a = g*sin(pitch).
            // This is a near-hover, low-roll approximation; altitude control comes later.
            float sinPitch = desiredAcceleration / gravity;
            float requestedPitchDegrees =
                Mathf.Asin(Mathf.Clamp(sinPitch, -1f, 1f)) * Mathf.Rad2Deg;
            float pitchLimit = Mathf.Clamp(maxSpeedPitchDegrees, 1f, 15f);

            speedTargetPitchDegrees = Mathf.Clamp(
                requestedPitchDegrees, -pitchLimit, pitchLimit);
        }

        private void CalculateMotorThrusts()
        {
            float maxThrust = aircraft.maximumThrustPerMotorN;

            // Equal thrust needed to balance weight while level.
            float baseThrust = Mathf.Clamp(
                body.mass * Physics.gravity.magnitude / 4f,
                0f,
                maxThrust);

            float pitchArm = aircraft.MotorPosition(0).z;

            float thrustChange =
                requestedPitchTorqueNm / (4f * pitchArm);

            // Respect motor limits while preserving total thrust.
            float availableChange =
                Mathf.Min(baseThrust, maxThrust - baseThrust);

            thrustChange = Mathf.Clamp(
                thrustChange,
                -availableChange,
                availableChange);

            frontThrustPerMotorN = baseThrust - thrustChange;
            rearThrustPerMotorN = baseThrust + thrustChange;
        }

        private float CommandForThrust(float targetThrustN)
        {
            targetThrustN = Mathf.Clamp(
                targetThrustN,
                0f,
                aircraft.maximumThrustPerMotorN);

            float low = 0f;
            float high = 1f;

            // Find the command that produces the requested thrust.
            for (int i = 0; i < 20; i++)
            {
                float middle = (low + high) * 0.5f;

                if (aircraft.ThrustAtCommand(middle) < targetThrustN)
                    low = middle;
                else
                    high = middle;
            }

            return (low + high) * 0.5f;
        }

        private void OnDisable()
        {
            // Release motor commands when this controller is disabled.
            if (aircraft != null)
                aircraft.SetAll(0f);
        }
    }
}
