using UnityEngine;

namespace HoverSchool
{
    [RequireComponent(typeof(Rigidbody))]
    public sealed class GroundContactSensor : MonoBehaviour
    {
        public bool TouchedGround { get; private set; }
        public void ResetContact() => TouchedGround = false;

        // The Rigidbody receives contacts from its compound child colliders too.
        // Latch the event until the next episode so a brief bounce cannot hide a crash.
        private void OnCollisionEnter(Collision collision) => Record(collision);
        private void OnCollisionStay(Collision collision) => Record(collision);
        private void Record(Collision collision)
        {
            if (collision.collider.GetComponentInParent<TrainingGround>() != null)
                TouchedGround = true;
        }
    }
}
