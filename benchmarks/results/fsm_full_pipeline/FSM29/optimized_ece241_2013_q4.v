module top_module (
    input clk,
    input reset,
    input [3:1] s,
    output fr3,
    output fr2,
    output fr1,
    output dfr
); 

    parameter A2 = 0, B1 = 1, B2 = 2, C1 = 3, C2 = 4, D1 = 5;
    reg [2:0] state, next;
    reg fr3_reg, fr2_reg, fr1_reg, dfr_reg;

    assign fr3 = fr3_reg;
    assign fr2 = fr2_reg;
    assign fr1 = fr1_reg;
    assign dfr = dfr_reg;

    always @(posedge clk) begin
        if (reset) begin
            state <= A2;
        end
        else begin
            state <= next;
        end
    end

    always @(*) begin
        case (state)
            A2: next = s[1] ? B1 : A2;
            B1: next = s[2] ? C1 : (s[1] ? B1 : A2);
            B2: next = s[2] ? C1 : (s[1] ? B2 : A2);
            C1: next = s[3] ? D1 : (s[2] ? C1 : B2);
            C2: next = s[3] ? D1 : (s[2] ? C2 : B2);
            D1: next = s[3] ? D1 : C2;
            default: next = 3'bxxx;
        endcase
    end

    always @(*) begin
        fr3_reg = 1'b0;
        fr2_reg = 1'b0;
        fr1_reg = 1'b0;
        dfr_reg = 1'b0;
        case (state)
            A2: begin fr3_reg = 1'b1; fr2_reg = 1'b1; fr1_reg = 1'b1; dfr_reg = 1'b1; end
            B1: begin fr3_reg = 1'b0; fr2_reg = 1'b1; fr1_reg = 1'b1; dfr_reg = 1'b0; end
            B2: begin fr3_reg = 1'b0; fr2_reg = 1'b1; fr1_reg = 1'b1; dfr_reg = 1'b1; end
            C1: begin fr3_reg = 1'b0; fr2_reg = 1'b0; fr1_reg = 1'b1; dfr_reg = 1'b0; end
            C2: begin fr3_reg = 1'b0; fr2_reg = 1'b0; fr1_reg = 1'b1; dfr_reg = 1'b1; end
            D1: begin fr3_reg = 1'b0; fr2_reg = 1'b0; fr1_reg = 1'b0; dfr_reg = 1'b0; end
            default: begin fr3_reg = 1'bx; fr2_reg = 1'bx; fr1_reg = 1'bx; dfr_reg = 1'bx; end
        endcase
    end

endmodule