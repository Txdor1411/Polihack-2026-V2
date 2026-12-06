using UnityEngine;

namespace HoverSchool
{
    // Keep V2's observation/action contract; version the changed reward and crash rules.
    public static class HoverRecoveryV3
    {
        public const string BehaviorName = "F450RecoveryV3";

        public static float RewardRate(float distance, float speed, float upright,
            float headingDot, float angularSpeed)
        {
            float near = 1f / (1f + Mathf.Pow(distance / .25f, 2));
            float still = 1f / (1f + Mathf.Pow(speed / .10f, 2));
            float approach = 1f / (1f + Mathf.Pow(distance / 2f, 2));
            float level = Mathf.Clamp01(upright);
            float heading = Mathf.Clamp01((headingDot + 1f) * .5f);
            float rotation = Mathf.Max(0f, angularSpeed);
            float calm = 1f / (1f + Mathf.Pow(rotation / .5f, 2));
            // Hover credit requires being upright AND rotating slowly. No fast-spin plateau:
            // the rotation cost continues increasing throughout the physical speed range.
            float hover = (.60f * near * still + .25f * near + .15f * approach)
                * level * level * calm * (.25f + .75f * heading);
            return hover - .15f * rotation - .10f * (1f - level);
        }

        public static string Failure(bool interactive, bool groundContact, Vector3 position,
            Vector3 velocity, Vector3 angularVelocity, float distance, float upright)
        {
            string invalidOrBoundary = RecoveryTask.Failure(interactive, true, position,
                velocity, angularVelocity, distance, upright);
            if (invalidOrBoundary == "Invalid physics state" || interactive) return invalidOrBoundary;
            return groundContact ? "Ground contact" : invalidOrBoundary;
        }
    }
}
