import type {
  RelationCardinalityState,
  RelationLifecycleState,
} from "#/contracts/index";

export const relation = Object.freeze({
  oneToOne(): RelationCardinalityState {
    return "one-to-one";
  },
  oneToMany(): RelationCardinalityState {
    return "one-to-many";
  },
  manyToOne(): RelationCardinalityState {
    return "many-to-one";
  },
  manyToMany(): RelationCardinalityState {
    return "many-to-many";
  },
  restrict(): RelationLifecycleState {
    return "restrict";
  },
  cascade(): RelationLifecycleState {
    return "cascade";
  },
  detach(): RelationLifecycleState {
    return "detach";
  },
  reset(): RelationLifecycleState {
    return "reset";
  },
});
