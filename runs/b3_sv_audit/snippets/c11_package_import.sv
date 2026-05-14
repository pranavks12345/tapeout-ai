package c11_pkg;
    typedef enum logic [1:0] { OP_ADD = 2'b00, OP_SUB = 2'b01, OP_NOP = 2'b10 } op_t;
endpackage

module c11_package_import
    import c11_pkg::*;
    (
        input  op_t        op,
        input  logic [3:0] a,
        input  logic [3:0] b,
        output logic [3:0] y
    );
    always_comb begin
        unique case (op)
            OP_ADD:  y = a + b;
            OP_SUB:  y = a - b;
            default: y = 4'b0;
        endcase
    end
endmodule
